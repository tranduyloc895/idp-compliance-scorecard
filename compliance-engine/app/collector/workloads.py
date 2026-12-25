"""
Đọc cấu hình thật của workload làm ngữ cảnh cho recommender (audit 5.4).

PolicyReport và VulnerabilityReport không có cổng, selector, probe hay volume, nên trước
đây rule và AI phải đoán các giá trị này và sinh bản vá không áp được.

Đây là dữ liệu bổ trợ: lỗi đọc chỉ ghi log, không ảnh hưởng `valid`, coverage hay điểm.
Không lấy env, command, args và lệnh exec của probe vì có thể chứa bí mật và ngữ cảnh
này được gửi tới Gemini.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from kubernetes_asyncio.client import ApiClient, AppsV1Api

logger = logging.getLogger(__name__)

WorkloadKey = tuple[Optional[str], str, str]  # (namespace, kind, name)

_KINDS = {
    "Deployment": "deployment",
    "StatefulSet": "stateful_set",
    "DaemonSet": "daemon_set",
}


async def collect_workload_specs(
    k8s_client: ApiClient, namespace: Optional[str] = None
) -> dict[WorkloadKey, dict[str, Any]]:
    """Tóm tắt spec của mọi Deployment/StatefulSet/DaemonSet. Không bao giờ raise."""
    api = AppsV1Api(k8s_client)
    out: dict[WorkloadKey, dict[str, Any]] = {}
    for kind, suffix in _KINDS.items():
        try:
            if namespace:
                resp = await getattr(api, f"list_namespaced_{suffix}")(namespace)
            else:
                resp = await getattr(api, f"list_{suffix}_for_all_namespaces")()
            for item in resp.items:
                obj = k8s_client.sanitize_for_serialization(item)
                meta = obj.get("metadata") or {}
                out[(meta.get("namespace"), kind, meta.get("name", ""))] = summarize_workload(obj)
        except Exception as exc:  # noqa: BLE001 — ngữ cảnh bổ trợ, không được làm hỏng scan
            logger.warning("Workload context for %s unavailable: %s", kind, str(exc)[:200])
    logger.info("Collected workload context for %d workloads", len(out))
    return out


def summarize_workload(obj: dict[str, Any]) -> dict[str, Any]:
    """Phần spec cần để viết bản vá, theo tên trường gốc của Kubernetes."""
    spec = obj.get("spec") or {}
    template = spec.get("template") or {}
    pod = template.get("spec") or {}
    return _compact(
        {
            "labels": (obj.get("metadata") or {}).get("labels"),
            "selector": (spec.get("selector") or {}).get("matchLabels"),
            "podLabels": (template.get("metadata") or {}).get("labels"),
            "podSecurityContext": pod.get("securityContext"),
            "containers": [_summarize_container(c) for c in pod.get("containers") or []],
            "volumes": [_summarize_volume(v) for v in pod.get("volumes") or []],
        }
    )


def _summarize_container(c: dict[str, Any]) -> dict[str, Any]:
    return _compact(
        {
            "name": c.get("name"),
            "image": c.get("image"),
            "ports": [p.get("containerPort") for p in c.get("ports") or []],
            "securityContext": c.get("securityContext"),
            "resources": c.get("resources"),
            "readinessProbe": _summarize_probe(c.get("readinessProbe")),
            "livenessProbe": _summarize_probe(c.get("livenessProbe")),
            "volumeMounts": [
                _compact({"name": m.get("name"), "mountPath": m.get("mountPath"), "readOnly": m.get("readOnly")})
                for m in c.get("volumeMounts") or []
            ],
        }
    )


def _summarize_volume(v: dict[str, Any]) -> dict[str, Any]:
    """Tên và loại volume. Thiếu loại thì AI từng đề xuất thay PVC bằng emptyDir."""
    source = next((k for k in v if k != "name"), "emptyDir")
    claim = (v.get("persistentVolumeClaim") or {}).get("claimName")
    return _compact({"name": v.get("name"), "type": source, "claimName": claim})


def _summarize_probe(probe: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not probe:
        return None
    if probe.get("httpGet"):
        return {"type": "httpGet", "path": probe["httpGet"].get("path"), "port": probe["httpGet"].get("port")}
    if probe.get("tcpSocket"):
        return {"type": "tcpSocket", "port": probe["tcpSocket"].get("port")}
    return {"type": "exec" if probe.get("exec") else "grpc"}


def _compact(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}
