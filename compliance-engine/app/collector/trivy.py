"""
TrivyCollector — Đọc VulnerabilityReport CRDs từ Kubernetes API.

Trivy Operator tự động scan images và tạo VulnerabilityReport trong namespace
của mỗi workload. ConfigAuditReport cũng được đọc nếu có.

API endpoint:
  - /apis/aquasecurity.github.io/v1alpha1/vulnerabilityreports
"""

from __future__ import annotations

import logging
from typing import Optional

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

    def _image_checks(self, report: dict) -> list[RawFinding]:
        """
        Check theo image: với mỗi mức, đếm CVE có bản sửa (`fixedVersion` khác
        rỗng). 0 → PASS, ≥ 1 → FAIL. Không phụ thuộc `ignoreUnfixed` của
        trivy-operator: CVE chưa có bản sửa không làm check FAIL.
        """
        resource_namespace, resource_kind, resource_name, container_name = self._resource_of(report)
        vulns = report.get("report", {}).get("vulnerabilities") or []
        checks = []
        for level in IMAGE_CHECK_LEVELS:
            fixable = sorted(
                {
                    v.get("vulnerabilityID", "CVE-UNKNOWN")
                    for v in vulns
                    if str(v.get("severity", "")).lower() == level and v.get("fixedVersion")
                }
            )
            checks.append(
                RawFinding(
                    source="trivy",
                    raw_data={
                        "check_level": level,
                        "fixable_count": len(fixable),
                        "vulnerability_ids": fixable,
                        "resource_name": resource_name,
                        "resource_kind": resource_kind,
                        "resource_namespace": resource_namespace,
                        "container_name": container_name,
                        "image": self._image_ref(report),
                    },
                )
            )
        return checks

    def _extract_vulnerabilities(self, report: dict) -> list[RawFinding]:
        """
        Parse VulnerabilityReport → list[RawFinding].

        Mỗi vulnerability entry trở thành 1 RawFinding với đầy đủ CVE info.
        """
        findings = []
        report_data = report.get("report", {})

        # Resource info từ labels (Trivy Operator gán labels chuẩn)
        resource_namespace, resource_kind, resource_name, container_name = self._resource_of(report)

        image_ref = self._image_ref(report)

        for vuln in report_data.get("vulnerabilities", []):
            severity = vuln.get("severity", "UNKNOWN").lower()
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
                    "package": vuln.get("resource", ""),
                    "installed_version": vuln.get("installedVersion", ""),
                    "fixed_version": vuln.get("fixedVersion", ""),
                    "severity": severity,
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
