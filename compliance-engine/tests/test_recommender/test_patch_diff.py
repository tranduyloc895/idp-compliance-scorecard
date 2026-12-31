"""YAML diff giữa bản vá và cấu hình đang chạy (đề cương 4.1, nội dung 6)."""

from __future__ import annotations

import pytest

from app.collector.workloads import summarize_workload
from app.models.finding import (
    ComplianceCategory,
    FindingStatus,
    FindingType,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.recommender import patch_diff
from app.recommender.ai_recommender import withhold_patch
from app.recommender.patch_diff import build_patch_diff

DEPLOYMENT = {
    "metadata": {"name": "web", "namespace": "shop", "labels": {"app": "web"}},
    "spec": {
        "selector": {"matchLabels": {"app": "web"}},
        "template": {
            "metadata": {"labels": {"app": "web"}},
            "spec": {
                "containers": [
                    {
                        "name": "app",
                        "image": "nginx:latest",
                        "command": ["top-secret"],
                        "env": [{"name": "TOKEN", "value": "top-secret"}],
                        "ports": [{"containerPort": 80}],
                        "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": False},
                        "livenessProbe": {"tcpSocket": {"port": 80}},
                        "volumeMounts": [{"name": "data", "mountPath": "/data"}],
                    },
                    {"name": "sidecar", "image": "envoy:1"},
                ],
                "volumes": [{"name": "data", "persistentVolumeClaim": {"claimName": "web-data"}}],
            },
        },
    },
}


def _finding(spec: dict | None = None) -> UnifiedComplianceFinding:
    return UnifiedComplianceFinding(
        finding_id="KYV-x-0123abcd",
        source="kyverno",
        category=ComplianceCategory.WORKLOAD_SECURITY,
        severity=Severity.HIGH,
        status=FindingStatus.FAIL,
        finding_type=FindingType.CHECK,
        resource=K8sResource(kind="Deployment", name="web", namespace="shop"),
        workload_kind="Deployment",
        workload_name="web",
        title="Policy violation: x",
        description="",
        raw_metadata={"workload_spec": spec} if spec else {},
    )


FINDING = _finding(summarize_workload(DEPLOYMENT))


def _patch(container: str, name: str = "web") -> str:
    return f"""
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: shop
spec:
  template:
    spec:
      containers:
{container}
"""


def _lines(diff: dict, sign: str) -> list[str]:
    return [ln[1:].strip() for ln in diff["text"].splitlines() if ln.startswith(sign)]


def test_only_the_changed_field_is_marked():
    diff = build_patch_diff(
        FINDING, _patch("        - name: app\n          securityContext:\n            readOnlyRootFilesystem: true")
    )
    assert diff["status"] == patch_diff.CHANGED
    assert _lines(diff, "-") == ["readOnlyRootFilesystem: false"]
    assert _lines(diff, "+") == ["readOnlyRootFilesystem: true"]
    # Container khác và trường cùng cấp không bị coi là đã xóa.
    assert "allowPrivilegeEscalation: false" in diff["text"]


def test_wrong_container_name_shows_up_as_an_added_container():
    diff = build_patch_diff(FINDING, _patch("        - name: nginx\n          image: nginx:1.27"))
    assert _lines(diff, "-") == []
    assert _lines(diff, "+") == ["- name: nginx", "image: nginx:1.27"]


def test_atomic_list_is_replaced_and_null_removes_a_field():
    diff = build_patch_diff(
        FINDING,
        _patch(
            "        - name: app\n          livenessProbe:\n            tcpSocket: null\n            httpGet: {path: /, port: 80}\n"
            "          securityContext:\n            capabilities: {drop: [ALL]}"
        ),
    )
    assert "tcpSocket:" in _lines(diff, "-")
    assert "httpGet:" in _lines(diff, "+") and "- ALL" in _lines(diff, "+")


def test_volume_source_change_is_visible():
    fix = """
apiVersion: apps/v1
kind: Deployment
metadata: {name: web}
spec:
  template:
    spec:
      volumes:
        - name: data
          persistentVolumeClaim: null
          emptyDir: {}
"""
    diff = build_patch_diff(FINDING, fix)
    assert "claimName: web-data" in _lines(diff, "-")
    assert "emptyDir: {}" in _lines(diff, "+")


def test_secrets_from_the_manifest_never_reach_the_diff():
    diff = build_patch_diff(FINDING, _patch("        - name: app\n          image: nginx@sha256:abc"))
    assert "top-secret" not in diff["text"] and "TOKEN" not in diff["text"]


@pytest.mark.parametrize(
    ("finding", "fix", "status"),
    [
        (FINDING, _patch("        - name: app\n          image: nginx:latest"), patch_diff.UNCHANGED),
        (_finding(), _patch("        - name: app\n          image: x"), patch_diff.NO_CONTEXT),
        (FINDING, "# Hướng dẫn: kiểm tra ứng dụng trước", patch_diff.NOT_COMPARABLE),
        (FINDING, "kind: KubeletConfiguration\nauthentication: {}", patch_diff.NOT_COMPARABLE),
        (FINDING, "kind: Deployment\n\tmetadata: x", patch_diff.INVALID_YAML),
        (FINDING, withhold_patch(_patch("        - name: app"), "volume"), patch_diff.WITHHELD),
        (FINDING, "", patch_diff.NOT_COMPARABLE),
    ],
)
def test_status_without_diff_text(finding, fix, status):
    assert build_patch_diff(finding, fix) == {"status": status, "text": None}


def test_new_resource_is_all_additions():
    diff = build_patch_diff(
        FINDING, "apiVersion: networking.k8s.io/v1\nkind: NetworkPolicy\nmetadata: {name: deny}\nspec: {podSelector: {}}"
    )
    assert diff["status"] == patch_diff.NEW_RESOURCE
    assert all(ln.startswith(("+", "@@")) for ln in diff["text"].splitlines())


def test_patch_for_another_workload_is_not_merged_into_this_one():
    diff = build_patch_diff(FINDING, _patch("        - name: app\n          image: x", name="other"))
    assert "name: other" in _lines(diff, "+") and _lines(diff, "-") == []
