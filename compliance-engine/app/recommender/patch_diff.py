"""
So bản vá với cấu hình đang chạy của workload để dashboard hiển thị YAML diff
(đề cương 4.1, nội dung 6).

Cấu hình hiện tại lấy từ `raw_metadata["workload_spec"]` mà collector lưu cùng lần quét
(app/collector/workloads.py), nên không gọi lại Kubernetes API. Bản tóm tắt này cố ý
không có env, command, args và lệnh exec của probe; diff vì vậy chỉ phản ánh các
trường đã thu thập.

Bản vá được gộp theo quy tắc strategic merge của `kubectl patch`: container, volume và
port gộp theo khóa, danh sách khác bị thay cả cụm, giá trị null xóa trường.
"""

from __future__ import annotations

import difflib
from typing import Any

import yaml

from app.models.finding import UnifiedComplianceFinding

WORKLOAD_KINDS = {"Deployment", "StatefulSet", "DaemonSet"}
_MERGE_KEYS = {
    "containers": "name",
    "initContainers": "name",
    "volumes": "name",
    "env": "name",
    "volumeMounts": "mountPath",
    "ports": "containerPort",
}

# Giá trị của `status`; frontend dịch sang câu hiển thị.
CHANGED = "changed"  # có khác biệt so với workload đang chạy
UNCHANGED = "unchanged"  # bản vá không đổi trường nào đã thu thập
NEW_RESOURCE = "new_resource"  # bản vá chỉ tạo tài nguyên mới (ví dụ NetworkPolicy)
NO_CONTEXT = "no_context"  # lần quét không có cấu hình của workload
NOT_COMPARABLE = "not_comparable"  # không phải manifest Kubernetes (file kubelet, hướng dẫn)
WITHHELD = "withheld"  # engine đã chặn bản vá, xem withhold_patch()
INVALID_YAML = "invalid_yaml"


def build_patch_diff(finding: UnifiedComplianceFinding, yaml_fix: str) -> dict[str, str | None]:
    """Trả `{"status", "text"}`; `text` là unified diff, None khi không so được."""
    if (yaml_fix or "").lstrip().startswith("# PATCH WITHHELD"):
        return _result(WITHHELD)
    try:
        docs = [d for d in yaml.safe_load_all(yaml_fix or "") if d is not None]
    except yaml.YAMLError:
        return _result(INVALID_YAML)

    docs = [d for d in docs if isinstance(d, dict) and d.get("kind") and isinstance(d.get("metadata"), dict)]
    if not docs:
        return _result(NOT_COMPARABLE)

    spec = (finding.raw_metadata or {}).get("workload_spec")
    current = _current_manifest(finding, spec) if spec else None
    parts: list[str] = []
    patches_workload = False
    for doc in docs:
        if doc["kind"] not in WORKLOAD_KINDS:
            parts.append(_unified({}, doc))
            continue
        patches_workload = True
        if current is None:
            return _result(NO_CONTEXT)
        # Sai kind hoặc tên thì kubectl sẽ tạo workload khác: hiện toàn bộ là dòng thêm.
        same = doc["kind"] == current["kind"] and doc["metadata"].get("name") == current["metadata"]["name"]
        parts.append(_unified(current, _merge(current, doc)) if same else _unified({}, doc))

    text = "\n".join(p for p in parts if p)
    if not text:
        return _result(UNCHANGED)
    return _result(CHANGED if patches_workload else NEW_RESOURCE, text)


def _result(status: str, text: str | None = None) -> dict[str, str | None]:
    return {"status": status, "text": text}


def _current_manifest(finding: UnifiedComplianceFinding, spec: dict[str, Any]) -> dict[str, Any]:
    """Dựng lại phần manifest đã biết từ bản tóm tắt của collector."""
    pod = _compact(
        {
            "securityContext": spec.get("podSecurityContext"),
            "containers": [_container(c) for c in spec.get("containers") or []],
            "volumes": [_volume(v) for v in spec.get("volumes") or []],
        }
    )
    return {
        "apiVersion": "apps/v1",
        "kind": finding.workload_kind or finding.resource.kind,
        "metadata": _compact(
            {
                "name": finding.workload_name or finding.resource.name,
                "namespace": finding.resource.namespace,
                "labels": spec.get("labels"),
            }
        ),
        "spec": _compact(
            {
                "selector": _compact({"matchLabels": spec.get("selector")}),
                "template": _compact({"metadata": _compact({"labels": spec.get("podLabels")}), "spec": pod}),
            }
        ),
    }


def _container(c: dict[str, Any]) -> dict[str, Any]:
    return _compact(
        {
            **c,
            "ports": [{"containerPort": p} for p in c.get("ports") or []],
            "readinessProbe": _probe(c.get("readinessProbe")),
            "livenessProbe": _probe(c.get("livenessProbe")),
        }
    )


def _probe(p: dict[str, Any] | None) -> dict[str, Any] | None:
    return {p["type"]: {k: v for k, v in p.items() if k != "type"}} if p and p.get("type") else None


def _volume(v: dict[str, Any]) -> dict[str, Any]:
    source = {k: val for k, val in v.items() if k not in ("name", "type")}
    return {"name": v.get("name"), str(v.get("type") or "emptyDir"): source}


def _merge(base: Any, patch: Any, key: str = "") -> Any:
    if isinstance(base, dict) and isinstance(patch, dict):
        out = dict(base)
        for k, v in patch.items():
            if v is None:
                out.pop(k, None)
            else:
                out[k] = _merge(out[k], v, k) if k in out else v
        return out
    if isinstance(base, list) and isinstance(patch, list) and key in _MERGE_KEYS:
        merge_key = _MERGE_KEYS[key]
        out = list(base)
        index = {item.get(merge_key): i for i, item in enumerate(base) if isinstance(item, dict)}
        for item in patch:
            i = index.get(item.get(merge_key)) if isinstance(item, dict) else None
            if i is None:
                out.append(item)
            else:
                out[i] = _merge(out[i], item)
        return out
    return patch


def _unified(before: dict[str, Any], after: dict[str, Any]) -> str:
    lines = difflib.unified_diff(_dump(before), _dump(after), lineterm="", n=3)
    # Bỏ tiêu đề ---/+++ và số dòng: số dòng thuộc bản dựng lại, không phải file trong Git.
    return "\n".join("@@" if ln.startswith("@@") else ln for ln in list(lines)[2:])


def _dump(doc: dict[str, Any]) -> list[str]:
    return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000).splitlines() if doc else []


def _compact(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}
