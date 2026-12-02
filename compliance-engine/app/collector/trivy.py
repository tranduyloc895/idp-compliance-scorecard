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


class TrivyCollector(BaseCollector):
    """
    Collector cho Trivy VulnerabilityReport CRDs.

    Đọc VulnerabilityReport, group by severity, tạo 1 RawFinding
    cho mỗi severity level có ít nhất 1 vuln (để scoring dùng severity weight).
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

    def _extract_vulnerabilities(self, report: dict) -> list[RawFinding]:
        """
        Parse VulnerabilityReport → list[RawFinding].

        Mỗi vulnerability entry trở thành 1 RawFinding với đầy đủ CVE info.
        """
        findings = []
        report_data = report.get("report", {})

        # Resource info từ labels (Trivy Operator gán labels chuẩn)
        resource_namespace, resource_kind, resource_name, container_name = self._resource_of(report)

        artifact = report_data.get("artifact", {})
        image_ref = f"{artifact.get('repository', 'unknown')}:{artifact.get('tag', 'unknown')}"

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
