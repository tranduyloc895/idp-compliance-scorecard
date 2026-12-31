"""
NormalizerMapper — Transform RawFinding → UnifiedComplianceFinding.

Xử lý tất cả 3 sources với logic mapping riêng cho từng source.
Output là UnifiedComplianceFinding chuẩn hóa để scorer và recommender dùng.
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime
from typing import Optional

from app.models.finding import (
    ComplianceCategory,
    FindingStatus,
    FindingType,
    K8sResource,
    RawFinding,
    Severity,
    UnifiedComplianceFinding,
)
from app.normalizer.schema import (
    get_kubebench_category,
    get_kubebench_status,
    get_kyverno_category_severity,
    get_trivy_severity,
    normalize_severity_from_str,
    normalize_status_from_kyverno,
)
from app.scorer.workloads import workload_of

logger = logging.getLogger(__name__)

# Kyverno autogen: rule `X` trên Pod thành `autogen-X` (Deployment...) và
# `autogen-cronjob-X` (CronJob). Cùng một check → cùng một finding.
_AUTOGEN_PREFIX = re.compile(r"^autogen-(cronjob-)?")

# Tiêu đề theo kết quả: trước đây check PASS cũng mang tên "Policy violation".
_KYVERNO_TITLE = {
    FindingStatus.FAIL: "Policy violation",
    FindingStatus.PASS: "Policy passed",
    FindingStatus.WARN: "Policy check",
    FindingStatus.SKIP: "Policy check",
}

# Thứ tự "xấu" khi gộp các kết quả của cùng một check
_STATUS_RANK = {
    FindingStatus.FAIL: 3,
    FindingStatus.WARN: 2,
    FindingStatus.PASS: 1,
    FindingStatus.SKIP: 0,
}


def _drop_stale_replicasets(findings: list[UnifiedComplianceFinding]) -> list[UnifiedComplianceFinding]:
    """
    Bỏ kết quả trên ReplicaSet khi cùng finding_id đã có kết quả trên chính
    controller (Deployment).

    ReplicaSet chỉ là bản sao pod template tại một revision. Sau rollout,
    Kubernetes giữ ReplicaSet cũ (0 replica, revisionHistoryLimit) và Kyverno
    vẫn giữ report của nó, nên "giữ kết quả xấu nhất" sẽ che bản sửa (lab 3,
    2026-12-04). Template hiện tại nằm ở kết quả của Deployment. Pod vẫn được
    tính vì là trạng thái chạy thật; Pod cũ bị xoá cùng report của nó.
    Trivy không có report cấp Deployment nên không bị ảnh hưởng.
    """
    with_controller = {
        f.finding_id
        for f in findings
        if f.workload_kind is not None and f.resource.kind == f.workload_kind
    }
    kept = [
        f
        for f in findings
        if not (
            f.resource.kind == "ReplicaSet"
            and f.workload_kind == "Deployment"
            and f.finding_id in with_controller
        )
    ]
    if len(kept) != len(findings):
        logger.info("Dropped %d ReplicaSet results superseded by their Deployment", len(findings) - len(kept))
    return kept


def merge_duplicates(findings: list[UnifiedComplianceFinding]) -> list[UnifiedComplianceFinding]:
    """
    Gộp finding trùng finding_id (cùng check, cùng workload), giữ kết quả xấu nhất.

    Ví dụ Kyverno báo require-run-as-non-root trên Deployment, ReplicaSet và Pod
    của cùng workload → 1 finding. Ưu tiên bản ghi trên chính workload
    (Deployment) làm đại diện khi trạng thái bằng nhau. Kết quả trên
    ReplicaSet bị bỏ khi đã có kết quả trên Deployment (xem
    `_drop_stale_replicasets`).
    """
    findings = _drop_stale_replicasets(findings)
    merged: dict[str, UnifiedComplianceFinding] = {}
    for f in findings:
        cur = merged.get(f.finding_id)
        if cur is None:
            merged[f.finding_id] = f
            continue
        f_rank, cur_rank = _STATUS_RANK[f.status], _STATUS_RANK[cur.status]
        if f_rank > cur_rank or (
            f_rank == cur_rank
            and f.resource.kind == f.workload_kind
            and cur.resource.kind != cur.workload_kind
        ):
            merged[f.finding_id] = f
    if len(merged) != len(findings):
        logger.info("Merged duplicate findings: %d → %d", len(findings), len(merged))
    return list(merged.values())


def enrich_workload_metadata(
    findings: list[UnifiedComplianceFinding],
    workload_specs: Optional[dict[tuple[Optional[str], str, str], dict[str, Any]]] = None,
) -> list[UnifiedComplianceFinding]:
    """
    Bổ sung `container_name` và `image` cho các finding thuộc cùng workload
    (ví dụ Kyverno PolicyReport không chứa tên container/image, nhưng Trivy
    VulnerabilityReport của cùng workload thì có).

    Giúp RuleBasedRecommender và AIRecommender render YAML patch bằng tên
    container và image thật của workload thay vì suy đoán/placeholder.

    `workload_specs` (từ `collector.workloads`) được gắn vào các check FAIL để
    recommender biết cổng, selector, probe và volume thật.
    """
    for f in findings:
        spec = (workload_specs or {}).get((f.resource.namespace, f.workload_kind or "", f.workload_name or ""))
        if spec and f.status == FindingStatus.FAIL and f.finding_type == FindingType.CHECK:
            f.raw_metadata = {**(f.raw_metadata or {}), "workload_spec": spec}

    workload_meta: dict[tuple[Optional[str], str, str], dict[str, str]] = {}
    for f in findings:
        if not (f.workload_kind and f.workload_name and f.raw_metadata):
            continue
        key = (f.resource.namespace, f.workload_kind, f.workload_name)
        entry = workload_meta.setdefault(key, {})
        container = f.raw_metadata.get("container_name")
        image = f.raw_metadata.get("image")
        if container and "container_name" not in entry:
            entry["container_name"] = str(container)
        if image and "image" not in entry:
            entry["image"] = str(image)
            if f.raw_metadata.get("image_digest"):
                entry["image_digest"] = str(f.raw_metadata["image_digest"])

    if not workload_meta:
        return findings

    for f in findings:
        if not (f.workload_kind and f.workload_name):
            continue
        key = (f.resource.namespace, f.workload_kind, f.workload_name)
        info = workload_meta.get(key)
        if not info:
            continue
        meta = dict(f.raw_metadata or {})
        changed = False
        if not meta.get("container_name") and info.get("container_name"):
            meta["container_name"] = info["container_name"]
            changed = True
        if not meta.get("image") and info.get("image"):
            meta["image"] = info["image"]
            if info.get("image_digest"):
                meta["image_digest"] = info["image_digest"]
            changed = True
        if changed:
            f.raw_metadata = meta

    return findings


class NormalizerMapper:
    """
    Maps RawFinding from any source → UnifiedComplianceFinding.

    Dispatch dựa trên raw_finding.source.
    """

    def normalize_all(self, raw_findings: list[RawFinding]) -> list[UnifiedComplianceFinding]:
        """
        Normalize tất cả raw findings.

        Findings không normalize được sẽ bị skip với log warning.
        """
        unified: list[UnifiedComplianceFinding] = []

        for raw in raw_findings:
            try:
                result = self.normalize(raw)
                if result:
                    unified.append(result)
            except Exception as e:
                logger.warning(
                    "Failed to normalize finding (source=%s): %s | data=%s",
                    raw.source,
                    e,
                    raw.raw_data,
                )

        logger.info(
            "Normalized %d/%d findings successfully",
            len(unified),
            len(raw_findings),
        )
        return unified

    def normalize(self, raw: RawFinding) -> Optional[UnifiedComplianceFinding]:
        """Dispatch normalize theo source."""
        if raw.source == "kyverno":
            return self._normalize_kyverno(raw)
        elif raw.source == "trivy":
            return self._normalize_trivy(raw)
        elif raw.source == "kube-bench":
            return self._normalize_kubebench(raw)
        else:
            logger.warning("Unknown source: %s", raw.source)
            return None

    # -----------------------------------------------------------------------
    # Kyverno
    # -----------------------------------------------------------------------

    def _normalize_kyverno(self, raw: RawFinding) -> UnifiedComplianceFinding:
        data = raw.raw_data

        policy_name = data.get("policy", "unknown")
        category, default_severity = get_kyverno_category_severity(policy_name)

        # Severity: dùng severity từ PolicyReport nếu có (override lookup table)
        severity_str = data.get("severity", "")
        severity = normalize_severity_from_str(severity_str) if severity_str else default_severity

        status = normalize_status_from_kyverno(data.get("result", "fail"))

        resource_kind = data.get("resource_kind", "Unknown")
        resource_name = data.get("resource_name", "unknown")
        resource_namespace = data.get("resource_namespace")

        workload = workload_of(resource_kind, resource_name, resource_namespace)
        rule_base = _AUTOGEN_PREFIX.sub("", data.get("rule", "") or "")

        # finding_id theo workload + rule (không theo tên Pod/ReplicaSet) → ổn định
        # qua các lần rollout, và trùng nhau giữa Deployment/ReplicaSet/Pod để gộp.
        subject = f"{workload[0]}/{workload[1]}" if workload else f"{resource_kind}/{resource_name}"
        finding_id = self._make_finding_id(
            "KYV", policy_name, resource_namespace, f"{subject}#{rule_base}"
        )

        return UnifiedComplianceFinding(
            finding_id=finding_id,
            source="kyverno",
            category=category,
            severity=severity,
            status=status,
            resource=K8sResource(
                kind=resource_kind,
                name=resource_name,
                namespace=resource_namespace,
            ),
            title=f"{_KYVERNO_TITLE[status]}: {policy_name}",
            description=data.get("message", f"Resource violates policy: {policy_name}"),
            collected_at=datetime.utcnow(),
            workload_kind=workload[0] if workload else None,
            workload_name=workload[1] if workload else None,
            raw_metadata=data,
        )

    # -----------------------------------------------------------------------
    # Trivy
    # -----------------------------------------------------------------------

    def _normalize_trivy(self, raw: RawFinding) -> UnifiedComplianceFinding:
        data = raw.raw_data
        if "check_level" in data:
            return self._normalize_trivy_image_check(raw)

        vuln_id = data.get("vulnerability_id", "CVE-UNKNOWN")
        severity = get_trivy_severity(data.get("severity", "unknown"))
        resource_name = data.get("resource_name", "unknown")
        resource_namespace = data.get("resource_namespace")

        # All Trivy findings → SUPPLY_CHAIN category
        category = ComplianceCategory.SUPPLY_CHAIN

        # Vulnerabilities: status = FAIL (nó tồn tại → violation)
        status = FindingStatus.FAIL

        package = data.get("package", "")
        installed = data.get("installed_version", "")
        fixed = data.get("fixed_version", "")
        image = data.get("image", "")

        description = (
            f"{data.get('description', '')} "
            f"[Package: {package} {installed}→fix: {fixed or 'no fix available'}] "
            f"[Image: {image}]"
        ).strip()

        resource_kind = data.get("resource_kind", "Deployment")
        workload = workload_of(resource_kind, resource_name, resource_namespace)
        subject = f"{workload[0]}/{workload[1]}" if workload else f"{resource_kind}/{resource_name}"

        # ID phải phân biệt container và package, không chỉ CVE + resource; theo
        # workload để ReplicaSet cũ/mới của cùng Deployment không đếm 2 lần.
        container = data.get("container_name", "")
        finding_id = self._make_finding_id(
            "TRV",
            vuln_id,
            resource_namespace,
            f"{subject}/{container}/{package}@{installed}",
        )

        return UnifiedComplianceFinding(
            finding_id=finding_id,
            source="trivy",
            category=category,
            severity=severity,
            status=status,
            resource=K8sResource(
                kind=resource_kind,
                name=resource_name,
                namespace=resource_namespace,
            ),
            title=data.get("title", f"Vulnerability: {vuln_id}"),
            description=description,
            collected_at=datetime.utcnow(),
            workload_kind=workload[0] if workload else None,
            workload_name=workload[1] if workload else None,
            finding_type=FindingType.VULNERABILITY,
            raw_metadata=data,
        )

    def _normalize_trivy_image_check(self, raw: RawFinding) -> UnifiedComplianceFinding:
        """
        Check theo image (P2): "image không có CVE <mức> có bản sửa".

        Severity của check = mức đang kiểm, nên penalty của scorer áp dụng như
        với Kyverno: FAIL check Critical trừ 15, FAIL check High trừ 5.
        """
        data = raw.raw_data
        level = str(data.get("check_level", "")).lower()
        count = int(data.get("fixable_count", 0))
        resource_kind = data.get("resource_kind", "ReplicaSet")
        resource_name = data.get("resource_name", "unknown")
        resource_namespace = data.get("resource_namespace")
        container = data.get("container_name", "")
        image = data.get("image", "")

        workload = workload_of(resource_kind, resource_name, resource_namespace)
        subject = f"{workload[0]}/{workload[1]}" if workload else f"{resource_kind}/{resource_name}"
        finding_id = self._make_finding_id("TRV-IMG", level.upper(), resource_namespace, f"{subject}/{container}")

        if count:
            ids = data.get("vulnerability_ids") or []
            shown = ", ".join(ids[:10]) + (f" (+{len(ids) - 10} more)" if len(ids) > 10 else "")
            description = f"{count} fixable {level.upper()} CVE(s) in image {image} (container {container}): {shown}"
        else:
            description = f"No fixable {level.upper()} CVE in image {image} (container {container})"

        return UnifiedComplianceFinding(
            finding_id=finding_id,
            source="trivy",
            category=ComplianceCategory.SUPPLY_CHAIN,
            severity=get_trivy_severity(level),
            status=FindingStatus.FAIL if count else FindingStatus.PASS,
            resource=K8sResource(kind=resource_kind, name=resource_name, namespace=resource_namespace),
            title=f"Image has no fixable {level.upper()} vulnerabilities",
            description=description,
            collected_at=datetime.utcnow(),
            workload_kind=workload[0] if workload else None,
            workload_name=workload[1] if workload else None,
            finding_type=FindingType.CHECK,
            raw_metadata=data,
        )

    # -----------------------------------------------------------------------
    # kube-bench
    # -----------------------------------------------------------------------

    def _normalize_kubebench(self, raw: RawFinding) -> UnifiedComplianceFinding:
        data = raw.raw_data

        test_number = data.get("test_number", "0.0.0")
        test_desc = data.get("test_desc", "Unknown CIS test")
        status_str = data.get("status", "WARN")

        category = get_kubebench_category(test_number)
        status = get_kubebench_status(status_str)

        # Severity từ raw_data (đã tính trong collector)
        severity = normalize_severity_from_str(data.get("severity", "medium"))

        finding_id = f"CIS-{test_number}"

        remediation = data.get("remediation", "")
        description = test_desc
        if remediation:
            description = f"{test_desc}. Remediation: {remediation}"

        return UnifiedComplianceFinding(
            finding_id=finding_id,
            source="kube-bench",
            category=category,
            severity=severity,
            status=status,
            resource=K8sResource(
                kind="Node",
                name="cluster",
                namespace=None,  # Cluster-scoped
            ),
            title=f"CIS {test_number}: {test_desc}",
            description=description,
            collected_at=datetime.utcnow(),
            raw_metadata=data,
        )

    # -----------------------------------------------------------------------
    # Utilities
    # -----------------------------------------------------------------------

    @staticmethod
    def _make_finding_id(prefix: str, policy: str, namespace: Optional[str], resource: str) -> str:
        """
        Tạo finding_id ngắn gọn và unique.

        Format: {PREFIX}-{hash[:8]}
        Full key được hash để tránh ID quá dài.
        """
        full_key = f"{prefix}:{policy}:{namespace or 'cluster'}:{resource}"
        short_hash = hashlib.sha256(full_key.encode()).hexdigest()[:8]
        # Sanitize policy name (chỉ giữ chữ cái và dấu gạch ngang)
        policy_short = policy.replace("/", "-").replace("_", "-")[:30]
        return f"{prefix}-{policy_short}-{short_hash}"
