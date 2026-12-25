"""
TrivyCollector — Đọc VulnerabilityReport CRDs từ Kubernetes API.

Trivy Operator tự động scan images và tạo VulnerabilityReport trong namespace
của mỗi workload. ConfigAuditReport cũng được đọc nếu có.

API endpoint:
  - /apis/aquasecurity.github.io/v1alpha1/vulnerabilityreports
"""

from __future__ import annotations

import logging
import math
from typing import Any, Optional

from kubernetes_asyncio.client import ApiClient, CustomObjectsApi

from app.collector.base import BaseCollector, CollectorOutput
from app.models.finding import RawFinding

logger = logging.getLogger(__name__)

# Trivy Operator CRD API group
TRIVY_GROUP = "aquasecurity.github.io"
TRIVY_VERSION = "v1alpha1"
VULN_REPORT_PLURAL = "vulnerabilityreports"
CONFIG_AUDIT_PLURAL = "configauditreports"

# Check theo image (phương án P2, 2026-12-10): mỗi VulnerabilityReport (một
# container của một workload) sinh một check PASS/FAIL cho mỗi mức "không có
# CVE <mức> có bản sửa". Ba mức khớp bộ lọc `trivy.severity` của trivy-operator
# (idp-gitops/platform/trivy-operator/values.yaml); LOW/UNKNOWN không bị chấm.
IMAGE_CHECK_LEVELS: tuple[str, ...] = ("critical", "high", "medium")

SEVERITY_SOURCE_TRIVY = "trivy"
SEVERITY_SOURCE_CVSS_FALLBACK = "cvss_fallback"


def _parse_positive_score(raw_score: Any) -> Optional[float]:
    """Chuyển `score` trong VulnerabilityReport thành float > 0, hoặc None."""
    if raw_score is None or raw_score == "" or isinstance(raw_score, bool):
        return None
    try:
        score = float(raw_score)
    except (TypeError, ValueError):
        return None
    if math.isnan(score) or math.isinf(score) or score <= 0.0:
        return None
    return score


def resolve_trivy_severity(raw_severity: Any, raw_score: Any) -> tuple[str, str]:
    """
    Suy `(severity, severity_source)` dùng chung cho `_image_checks()` và
    `_extract_vulnerabilities()`.

    - `severity`: chữ thường (`critical`, `high`, `medium`, `low`, `unknown`, ...).
    - `severity_source`: `"trivy"` hoặc `"cvss_fallback"`.
    - Chỉ suy theo thang CVSS v3 (9.0 / 7.0 / 4.0) khi `raw_severity` là `UNKNOWN`
      (hoặc rỗng) và `score > 0` — khắc phục bug upstream `trivy-operator`
      `pkg/vulnerabilityreport/io.go#L154` (#3022, #3147) ghi đè `UNKNOWN` khi
      `SeveritySource` rỗng. Không ghi đè mức độ mà Trivy đã gán sẵn.
    """
    raw_str = "" if raw_severity is None else str(raw_severity).strip().lower()
    sev = raw_str or "unknown"
    if sev != "unknown":
        return sev, SEVERITY_SOURCE_TRIVY

    score = _parse_positive_score(raw_score)
    if score is None:
        return "unknown", SEVERITY_SOURCE_TRIVY

    if score >= 9.0:
        return "critical", SEVERITY_SOURCE_CVSS_FALLBACK
    if score >= 7.0:
        return "high", SEVERITY_SOURCE_CVSS_FALLBACK
    if score >= 4.0:
        return "medium", SEVERITY_SOURCE_CVSS_FALLBACK
    return "low", SEVERITY_SOURCE_CVSS_FALLBACK


class TrivyCollector(BaseCollector):
    """
    Collector cho Trivy VulnerabilityReport CRDs.

    Mỗi VulnerabilityReport sinh:
      - 1 RawFinding cho mỗi CVE (finding_type = vulnerability, chi tiết), và
      - 1 RawFinding check cho mỗi mức trong IMAGE_CHECK_LEVELS (finding_type =
        check, được chấm điểm). Report 0 CVE vẫn sinh đủ check PASS.
    """

    def __init__(self, k8s_client: ApiClient) -> None:
        super().__init__(k8s_client)
        self.custom_api = CustomObjectsApi(k8s_client)

    source_name = "trivy"

    async def _collect(self, namespace: Optional[str] = None) -> CollectorOutput:
        """
        Collect VulnerabilityReports. Mỗi vulnerability thành 1 finding riêng.

        Report có 0 lỗ hổng vẫn được tính vào `covered` — đó là bằng chứng
        workload đã được quét và sạch, khác với chưa có report (audit 5.2).
        """
        out = CollectorOutput()
        if namespace:
            reports = await self._get_namespace_reports(namespace)
        else:
            reports = await self._get_all_reports()

        for report in reports:
            out.findings.extend(self._extract_vulnerabilities(report))
            out.findings.extend(self._image_checks(report))
            ns, kind, name, _ = self._resource_of(report)
            if ns:
                out.covered.add((ns, kind, name))

        out.reports = len(reports)
        logger.info(
            "TrivyCollector: collected %d findings from %d VulnerabilityReports",
            len(out.findings),
            len(reports),
        )
        return out

    async def _get_namespace_reports(self, namespace: str) -> list[dict]:
        response = await self.custom_api.list_namespaced_custom_object(
            group=TRIVY_GROUP,
            version=TRIVY_VERSION,
            namespace=namespace,
            plural=VULN_REPORT_PLURAL,
        )
        return response.get("items", [])

    async def _get_all_reports(self) -> list[dict]:
        response = await self.custom_api.list_cluster_custom_object(
            group=TRIVY_GROUP,
            version=TRIVY_VERSION,
            plural=VULN_REPORT_PLURAL,
        )
        return response.get("items", [])

    @staticmethod
    def _resource_of(report: dict) -> tuple[str, str, str, str]:
        """(namespace, kind, name, container) từ labels chuẩn của Trivy Operator."""
        metadata = report.get("metadata", {})
        labels = metadata.get("labels", {})
        return (
            labels.get("trivy-operator.resource.namespace", metadata.get("namespace", "")),
            labels.get("trivy-operator.resource.kind", "ReplicaSet"),
            labels.get("trivy-operator.resource.name", metadata.get("name", "unknown")),
            labels.get("trivy-operator.container.name", ""),
        )

    @staticmethod
    def _image_ref(report: dict) -> str:
        artifact = report.get("report", {}).get("artifact", {})
        return f"{artifact.get('repository', 'unknown')}:{artifact.get('tag', 'unknown')}"

    @staticmethod
    def _image_digest(report: dict) -> str:
        return str(report.get("report", {}).get("artifact", {}).get("digest") or "")

    def _image_checks(self, report: dict) -> list[RawFinding]:
        """
        Check theo image: với mỗi mức, đếm CVE có bản sửa (`fixedVersion` khác
        rỗng). 0 → PASS, ≥ 1 → FAIL. Không phụ thuộc `ignoreUnfixed` của
        trivy-operator: CVE chưa có bản sửa không làm check FAIL.

        Dùng chung `resolve_trivy_severity` với `_extract_vulnerabilities`. Nếu
        còn CVE `UNKNOWN` có bản sửa nhưng không có `score > 0`, giữ nguyên
        `UNKNOWN`, đếm và ghi log cảnh báo để không bỏ sót âm thầm.
        """
        resource_namespace, resource_kind, resource_name, container_name = self._resource_of(report)
        image_ref = self._image_ref(report)
        vulns = report.get("report", {}).get("vulnerabilities") or []
        resolved = [
            (v, *resolve_trivy_severity(v.get("severity", "UNKNOWN"), v.get("score")))
            for v in vulns
        ]

        unscored_fixable = [
            v for v, sev, _ in resolved if sev == "unknown" and v.get("fixedVersion")
        ]
        if unscored_fixable:
            unscored_ids = sorted(
                {v.get("vulnerabilityID", "CVE-UNKNOWN") for v in unscored_fixable}
            )
            shown = ", ".join(unscored_ids[:10]) + (
                f" (+{len(unscored_ids) - 10} more)" if len(unscored_ids) > 10 else ""
            )
            logger.warning(
                "TrivyCollector: %d fixable UNKNOWN vulnerability entries (%d unique CVEs) "
                "have no positive CVSS score and remain UNKNOWN on %s/%s (ns=%s, image=%s): %s",
                len(unscored_fixable),
                len(unscored_ids),
                resource_kind,
                resource_name,
                resource_namespace or "cluster",
                image_ref,
                shown,
            )

        checks = []
        for level in IMAGE_CHECK_LEVELS:
            fixable = sorted(
                {
                    v.get("vulnerabilityID", "CVE-UNKNOWN")
                    for v, sev, _ in resolved
                    if sev == level and v.get("fixedVersion")
                }
            )
            fallback_ids = sorted(
                {
                    v.get("vulnerabilityID", "CVE-UNKNOWN")
                    for v, sev, src in resolved
                    if sev == level
                    and v.get("fixedVersion")
                    and src == SEVERITY_SOURCE_CVSS_FALLBACK
                }
            )
            severity_source = (
                SEVERITY_SOURCE_CVSS_FALLBACK if fallback_ids else SEVERITY_SOURCE_TRIVY
            )
            checks.append(
                RawFinding(
                    source="trivy",
                    raw_data={
                        "check_level": level,
                        "fixable_count": len(fixable),
                        "vulnerability_ids": fixable,
                        "severity_source": severity_source,
                        "cvss_fallback_count": len(fallback_ids),
                        "unscored_fixable_unknown_count": len(unscored_fixable),
                        "resource_name": resource_name,
                        "resource_kind": resource_kind,
                        "resource_namespace": resource_namespace,
                        "container_name": container_name,
                        "image": image_ref,
                        "image_digest": self._image_digest(report),
                    },
                )
            )
        return checks

    def _extract_vulnerabilities(self, report: dict) -> list[RawFinding]:
        """
        Parse VulnerabilityReport → list[RawFinding].

        Mỗi vulnerability entry trở thành 1 RawFinding với đầy đủ CVE info và
        `severity_source` (`trivy` hoặc `cvss_fallback`).
        """
        findings = []
        report_data = report.get("report", {})

        # Resource info từ labels (Trivy Operator gán labels chuẩn)
        resource_namespace, resource_kind, resource_name, container_name = self._resource_of(report)

        image_ref = self._image_ref(report)

        for vuln in report_data.get("vulnerabilities", []):
            severity, severity_source = resolve_trivy_severity(
                vuln.get("severity", "UNKNOWN"),
                vuln.get("score"),
            )
            vuln_id = vuln.get("vulnerabilityID", "CVE-UNKNOWN")

            raw_finding = RawFinding(
                source="trivy",
                raw_data={
                    "vulnerability_id": vuln_id,
                    "resource_name": resource_name,
                    "resource_kind": resource_kind,
                    "resource_namespace": resource_namespace,
                    "container_name": container_name,
                    "image": image_ref,
                    "image_digest": self._image_digest(report),
                    "package": vuln.get("resource", ""),
                    "installed_version": vuln.get("installedVersion", ""),
                    "fixed_version": vuln.get("fixedVersion", ""),
                    "severity": severity,
                    "severity_source": severity_source,
                    "title": vuln.get("title", f"Vulnerability: {vuln_id}"),
                    "description": vuln.get("description", ""),
                    "primary_link": vuln.get("primaryLink", ""),
                    "score": vuln.get("score", 0.0),
                    # Summary for quick stats
                    "summary": report_data.get("summary", {}),
                },
            )
            findings.append(raw_finding)

        return findings
