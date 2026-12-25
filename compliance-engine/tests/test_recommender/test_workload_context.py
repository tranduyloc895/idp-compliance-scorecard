"""Ngữ cảnh workload thật cho recommender: thu thập, gắn vào finding, dùng trong rule và prompt."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import yaml

from app.collector import workloads
from app.collector.workloads import collect_workload_specs, summarize_workload
from app.models.finding import (
    ComplianceCategory,
    FindingStatus,
    FindingType,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.normalizer.mapper import enrich_workload_metadata
from app.recommender.ai_recommender import (
    AIRecommendationSchema,
    AIRecommender,
    _format_workload_context,
    find_data_volume_conflict,
    withhold_patch,
)
from app.recommender.rules import RuleBasedRecommender

DIGEST = "sha256:" + "b" * 64

DEPLOYMENT = {
    "metadata": {"name": "db", "namespace": "shop", "labels": {"app": "db"}},
    "spec": {
        "selector": {"matchLabels": {"app": "db"}},
        "template": {
            "metadata": {"labels": {"app": "db"}},
            "spec": {
                "containers": [
                    {
                        "name": "main",
                        "image": "registry.example/nginx:1.0",
                        "args": ["--password=top-secret"],
                        "env": [{"name": "TOKEN", "value": "top-secret"}],
                        "ports": [{"containerPort": 80}],
                        "readinessProbe": {"exec": {"command": ["check", "top-secret"]}},
                        "volumeMounts": [{"name": "tmp", "mountPath": "/tmp"}],
                    }
                ],
                "volumes": [{"name": "tmp", "emptyDir": {}}],
            },
        },
    },
}


def _finding(policy: str, spec: dict | None = None, **meta) -> UnifiedComplianceFinding:
    raw = {"policy": policy, "container_name": "main", "image": "nginx:1.0", **meta}
    if spec:
        raw["workload_spec"] = spec
    return UnifiedComplianceFinding(
        finding_id=f"KYV-{policy}-0123abcd",
        source="kyverno",
        category=ComplianceCategory.WORKLOAD_SECURITY,
        severity=Severity.HIGH,
        status=FindingStatus.FAIL,
        finding_type=FindingType.CHECK,
        resource=K8sResource(kind="Deployment", name="db", namespace="shop"),
        workload_kind="Deployment",
        workload_name="db",
        title=f"Policy violation: {policy}",
        description="",
        raw_metadata=raw,
    )


def _container(yaml_fix: str) -> dict:
    return yaml.safe_load(yaml_fix)["spec"]["template"]["spec"]["containers"][0]


def test_summary_keeps_patch_fields_and_never_leaks_env_args_or_commands():
    spec = summarize_workload(DEPLOYMENT)
    assert spec["selector"] == {"app": "db"}
    assert spec["containers"][0]["ports"] == [80]
    assert spec["containers"][0]["readinessProbe"] == {"type": "exec"}
    assert "top-secret" not in str(spec)


@pytest.mark.asyncio
async def test_missing_permission_only_drops_context(monkeypatch):
    class Api:
        def __init__(self, _client):
            pass

        async def list_deployment_for_all_namespaces(self):
            return SimpleNamespace(items=[DEPLOYMENT])

        async def list_stateful_set_for_all_namespaces(self):
            raise PermissionError("403 Forbidden")

        async def list_daemon_set_for_all_namespaces(self):
            raise PermissionError("403 Forbidden")

    monkeypatch.setattr(workloads, "AppsV1Api", Api)
    client = SimpleNamespace(sanitize_for_serialization=lambda x: x)
    assert list(await collect_workload_specs(client)) == [("shop", "Deployment", "db")]


def test_context_is_attached_to_failed_checks_only():
    failed, passed, cve = _finding("p"), _finding("p"), _finding("p")
    passed.status = FindingStatus.PASS
    cve.finding_type = FindingType.VULNERABILITY
    enrich_workload_metadata([failed, passed, cve], {("shop", "Deployment", "db"): {"selector": {"app": "db"}}})
    assert failed.raw_metadata["workload_spec"] == {"selector": {"app": "db"}}
    assert "workload_spec" not in passed.raw_metadata and "workload_spec" not in cve.raw_metadata


def test_digest_follows_the_image_between_findings():
    trivy, kyverno = _finding("a", image_digest=DIGEST), _finding("b")
    kyverno.raw_metadata = {"policy": "b"}
    enrich_workload_metadata([trivy, kyverno])
    assert kyverno.raw_metadata["image_digest"] == DIGEST


def test_latest_tag_uses_running_digest_with_the_real_registry():
    rec = RuleBasedRecommender().get_recommendation(
        _finding("disallow-latest-tag", summarize_workload(DEPLOYMENT), image_digest=DIGEST)
    )
    assert _container(rec.yaml_fix)["image"] == f"registry.example/nginx@{DIGEST}"


def test_latest_tag_without_digest_gives_guidance_not_an_invented_tag():
    rec = RuleBasedRecommender().get_recommendation(_finding("disallow-latest-tag"))
    assert yaml.safe_load(rec.yaml_fix) is None
    assert ":pinned" not in rec.yaml_fix


def test_probe_uses_real_container_port():
    rec = RuleBasedRecommender().get_recommendation(_finding("require-probes", summarize_workload(DEPLOYMENT)))
    c = _container(rec.yaml_fix)
    assert c["readinessProbe"]["httpGet"]["port"] == c["livenessProbe"]["httpGet"]["port"] == 80


def test_probe_rule_does_not_break_non_http_service_that_already_has_probes():
    spec = summarize_workload(DEPLOYMENT)
    spec["containers"][0]["livenessProbe"] = {"type": "tcpSocket", "port": 5432}
    rec = RuleBasedRecommender().get_recommendation(_finding("require-probes", spec))
    assert yaml.safe_load(rec.yaml_fix) is None
    assert "PolicyException" in rec.yaml_fix


def test_read_only_rootfs_adds_missing_paths_and_keeps_existing_mounts():
    rec = RuleBasedRecommender().get_recommendation(
        _finding("require-read-only-rootfs", summarize_workload(DEPLOYMENT))
    )
    mounts = {m["mountPath"] for m in _container(rec.yaml_fix)["volumeMounts"]}
    assert mounts == {"/var/run", "/var/cache/nginx"}  # /tmp đã được mount sẵn
    volumes = yaml.safe_load(rec.yaml_fix)["spec"]["template"]["spec"]["volumes"]
    assert {v["name"] for v in volumes} == {m["name"] for m in _container(rec.yaml_fix)["volumeMounts"]}


def test_prompt_context_contains_live_spec_and_digest():
    text = _format_workload_context(_finding("p", summarize_workload(DEPLOYMENT), image_digest=DIGEST))
    assert DIGEST in text and '"selector"' in text and "80" in text


# --- Chốt chặn mất dữ liệu (thực nghiệm v2: AI thay PVC của redis/dynamodb bằng emptyDir) ---

LIVE = {
    "containers": [{"name": "redis", "volumeMounts": [{"name": "data", "mountPath": "/data"}]}],
    "volumes": [{"name": "data", "type": "persistentVolumeClaim", "claimName": "redis-data"}],
}


def _patch(volumes: str, mounts: str) -> str:
    return (
        "spec:\n  template:\n    spec:\n"
        f"      volumes: {volumes}\n"
        f"      containers: [{{name: redis, volumeMounts: {mounts}}}]\n"
    )


def test_summary_reports_volume_type_and_claim():
    obj = {
        "spec": {
            "template": {
                "spec": {
                    "volumes": [
                        {"name": "data", "persistentVolumeClaim": {"claimName": "redis-data"}},
                        {"name": "tmp", "emptyDir": {}},
                    ]
                }
            }
        }
    }
    assert summarize_workload(obj)["volumes"] == [
        {"name": "data", "type": "persistentVolumeClaim", "claimName": "redis-data"},
        {"name": "tmp", "type": "emptyDir"},
    ]


@pytest.mark.parametrize(
    ("volumes", "mounts"),
    [
        ("[{name: data, emptyDir: {}}]", "[{name: data, mountPath: /data}]"),
        ("[{name: data, persistentVolumeClaim: {claimName: other}}]", "[]"),
        # API chấp nhận trường hợp này: mount khác đè lên /data
        ("[{name: scratch, emptyDir: {}}]", "[{name: scratch, mountPath: /data}]"),
    ],
)
def test_data_volume_conflicts_are_detected(volumes, mounts):
    assert find_data_volume_conflict(_patch(volumes, mounts), LIVE)


@pytest.mark.parametrize(
    "patch",
    [
        _patch("[{name: tmp, emptyDir: {}}]", "[{name: tmp, mountPath: /tmp}]"),
        _patch("[{name: data, persistentVolumeClaim: {claimName: redis-data}}]", "[{name: data, mountPath: /data}]"),
        _patch("[{name: data}]", "[]"),
        "# only guidance",
        "spec:\n\tbroken",
        "just text",
        "spec: {template: {spec: {volumes: null, containers: null}}}",
    ],
)
def test_safe_or_unusable_patches_are_left_alone(patch):
    assert find_data_volume_conflict(patch, LIVE) is None
    assert find_data_volume_conflict(patch, None) is None


def test_withheld_patch_is_only_comments():
    text = withhold_patch(_patch("[{name: data, emptyDir: {}}]", "[]"), "reason")
    assert yaml.safe_load(text) is None
    assert "reason" in text and "emptyDir" in text


@pytest.mark.asyncio
async def test_recommend_withholds_patch_that_would_detach_data():
    unsafe = _patch("[{name: data, emptyDir: {}}]", "[]")
    reply = AIRecommendationSchema(root_cause="r", yaml_fix=unsafe, impact_if_unfixed="i")
    rec = AIRecommender.__new__(AIRecommender)
    rec.model = "test-model"
    rec._call_gemini = AsyncMock(return_value=SimpleNamespace(text=reply.model_dump_json(), usage_metadata=None))
    out = await rec.recommend(_finding("require-read-only-rootfs", LIVE))
    assert out.yaml_fix.startswith("# PATCH WITHHELD")
    assert yaml.safe_load(out.yaml_fix) is None


def test_guard_catches_the_real_v2_outputs():
    """Đúng 5 bản vá redis/dynamodb đã thay PVC bằng emptyDir và 2 bản vá mariadb bịa tên PVC."""
    root = Path(__file__).parents[3]
    raw = json.loads((root / "docs/evidence/ai/20261225-patch-v2/raw_outputs.json").read_text(encoding="utf-8"))
    flagged = Counter()
    for row in raw:
        if row["approach"] not in ("ai_context_v2", "rule_v2") or not row["sample_id"].startswith("H"):
            continue
        name = {"H04": "checkout-redis", "H22": "cart-dynamodb", "H16": "catalog-mysql", "H10": "orders-postgres"}.get(
            row["sample_id"]
        )
        if not name:
            continue
        manifest = root / f"idp-gitops/apps/databases/{name}/deployment.yaml"
        live = summarize_workload(yaml.safe_load(manifest.read_text(encoding="utf-8")))
        if find_data_volume_conflict(row["yaml_fix"], live):
            flagged[row["approach"], row["sample_id"]] += 1
    assert flagged == {("ai_context_v2", "H04"): 3, ("ai_context_v2", "H22"): 2, ("ai_context_v2", "H16"): 2}
