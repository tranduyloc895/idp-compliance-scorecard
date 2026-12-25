"""Ngữ cảnh workload thật cho recommender: thu thập, gắn vào finding, dùng trong rule và prompt."""

from __future__ import annotations

from types import SimpleNamespace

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
from app.recommender.ai_recommender import _format_workload_context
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
