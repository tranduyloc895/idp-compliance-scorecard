"""
Tests cho scripts/check_patch_applicability.py — chỉ phần không cần cluster.

Phần cần `kind` + Kyverno CLI chạy trong workflow `exp-patch-applicability`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).parents[2] / "scripts" / "check_patch_applicability.py"


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("check_patch_applicability", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _pod(**status):
    return {"status": {"containerStatuses": [{"ready": False, "restartCount": 0, "state": {}, **status}]}}


def test_refuses_non_kind_context(mod):
    with pytest.raises(SystemExit, match="only kind-"):
        mod.Cluster("arn:aws:eks:us-east-1:000000000000:cluster/ecommerce-cluster")


def test_saved_outputs_contain_the_63_planned_patches(mod):
    raw = json.loads(mod.RAW_OUTPUTS.read_text(encoding="utf-8"))
    counts = Counter(r["approach"] for r in raw if r["sample_id"] in mod.KYVERNO_SAMPLES)
    assert counts == {"rule_based": 9, "ai_basic": 27, "ai_context_enriched": 27}


@pytest.mark.parametrize(
    ("finding_id", "policy"),
    [("KYV-require-probes-70cc79e8", "require-probes"), ("KYV-disallow-latest-tag-59d5e4c1", "disallow-latest-tag")],
)
def test_policy_from_finding_id(mod, finding_id, policy):
    assert mod.policy_from_finding_id(finding_id) == policy


def test_select_patch_doc_accepts_fragment_without_kind(mod):
    assert mod.select_patch_doc("spec:\n  replicas: 1\n") == {"spec": {"replicas": 1}}


def test_select_patch_doc_skips_other_kinds(mod):
    text = "kind: ConfigMap\n---\nkind: Deployment\nspec: {replicas: 2}\n"
    assert mod.select_patch_doc(text)["spec"] == {"replicas": 2}


@pytest.mark.parametrize("bad", ["", None, "spec:\n\ttemplate: 1", "kind: Pod", "just text"])
def test_select_patch_doc_rejects_unusable(mod, bad):
    with pytest.raises(ValueError):
        mod.select_patch_doc(bad)


def test_parse_policy_report_any_failed_rule_fails_policy(mod):
    text = """Applying 8 policy rules to 1 resource...
apiVersion: openreports.io/v1alpha1
kind: ClusterReport
results:
- {policy: disallow-latest-tag, rule: a, result: pass}
- {policy: disallow-latest-tag, rule: b, result: fail}
- {policy: require-probes, rule: c, result: pass}
- {policy: require-labels, rule: d, result: skip}
pass: 2, fail: 1, warn: 0, error: 0, skip: 1
"""
    assert mod.parse_policy_report(text) == {"disallow-latest-tag": "fail", "require-probes": "pass"}


def test_judge_policies(mod):
    before = {"target": "fail", "ok": "pass", "other": "fail"}
    assert mod.judge_policies(before, {"target": "pass", "ok": "pass", "other": "fail"}, "target")[0]
    assert not mod.judge_policies(before, {"target": "fail", "ok": "pass"}, "target")[0]
    ok, why, regressions = mod.judge_policies(before, {"target": "pass", "ok": "fail"}, "target")
    assert (ok, regressions) == (False, ["ok"]) and "regression" in why


def test_strip_server_fields_does_not_mutate_input(mod):
    obj = {"metadata": {"name": "a", "namespace": "x", "uid": "1", "resourceVersion": "2"}, "spec": {}, "status": {}}
    out = mod.strip_server_fields(obj, "patch-001")
    assert out == {"metadata": {"name": "a", "namespace": "patch-001"}, "spec": {}}
    assert obj["metadata"]["uid"] == "1"


def test_extract_images_ignores_comments(mod):
    text = "# image: a:1\nspec:\n  containers:\n  - image: b:2\n  - image: b:2\n"
    assert mod.extract_images(text) == ["b:2"]


@pytest.mark.parametrize(
    ("pod", "state"),
    [
        (_pod(ready=True, state={"running": {}}), "ready"),
        (_pod(state={"running": {}}), "waiting"),
        (_pod(restartCount=1), "failed"),
        (_pod(state={"waiting": {"reason": "CreateContainerConfigError"}}), "failed"),
        (_pod(state={"waiting": {"reason": "ErrImagePull", "message": "nginx:pinned: not found"}}), "failed"),
        (_pod(state={"waiting": {"reason": "ContainerCreating"}}), "waiting"),
    ],
)
def test_classify_pods(mod, pod, state):
    assert mod.classify_pods([pod])[0] == state


def test_registry_rate_limit_is_not_blamed_on_the_patch(mod):
    pod = _pod(state={"waiting": {"reason": "ErrImagePull", "message": "429 toomanyrequests: rate limit"}})
    with pytest.raises(mod.InfraError):
        mod.classify_pods([pod])


def test_wilson_matches_known_value(mod):
    assert mod.wilson(16, 20) == (58.4, 91.9)


def test_summarize_requires_all_four_stages(mod):
    def res(approach, run, runtime):
        return mod.PatchResult(
            "S01", approach, run, "workload-a-poor", "p",
            parse="pass", api="pass", policy_fixed="pass", runtime=runtime,
            failed_stage="" if runtime == "pass" else "runtime", reason="" if runtime == "pass" else "crash",
        )  # fmt: skip

    out = mod.summarize([res("rule_based", 1, "pass"), res("ai_basic", 1, "fail"), res("ai_basic", 2, "pass")])
    assert out["rule_based"]["run1"]["applicable_pct"] == 100.0
    assert out["ai_basic"]["run1"]["applicable_pct"] == 0.0
    assert out["ai_basic"]["run1"]["policy_fixed_pct"] == 100.0
    assert out["ai_basic"]["all_runs"]["applicable"] == 1
    assert out["ai_basic"]["failure_reasons"] == {"runtime: crash": 1}
