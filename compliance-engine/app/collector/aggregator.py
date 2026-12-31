"""
ComplianceAggregator — Orchestrate tất cả collectors.

Thu thập song song từ 3 sources: Kyverno, Trivy, kube-bench.
Sau đó deduplicate findings có cùng resource + policy.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from kubernetes_asyncio.client import ApiClient

from app.collector.base import SourceResult, SourceStatus
from app.collector.kyverno import KyvernoCollector
from app.collector.trivy import TrivyCollector
from app.collector.kubebench import KubeBenchCollector
from app.collector.workloads import WorkloadKey, collect_workload_specs
from app.models.finding import RawFinding

logger = logging.getLogger(__name__)


@dataclass
class CollectionResult:
    findings: list[RawFinding] = field(default_factory=list)
    sources: dict[str, SourceResult] = field(default_factory=dict)
    # Ngữ cảnh cho recommender, không phải nguồn chấm điểm
    workloads: dict[WorkloadKey, dict[str, Any]] = field(default_factory=dict)


class ComplianceAggregator:
    """
    Orchestrates parallel data collection from all 3 compliance sources.

    Deduplication strategy: hash(source + resource_kind + resource_name + policy/vuln_id)
    Nếu cùng hash → chỉ giữ entry đầu tiên (latest PolicyReport wins).
    """

    def __init__(self, k8s_client: Optional[ApiClient], fixtures_dir: Optional[str] = None) -> None:
        self._k8s_client = None if fixtures_dir else k8s_client
        self._fixtures_dir = fixtures_dir
        if fixtures_dir:
            # COLLECTOR_MODE=fixtures: đọc file JSON, không cần cluster.
            from pathlib import Path

            from app.collector.fixtures import (
                FixtureKubeBenchCollector,
                FixtureKyvernoCollector,
                FixtureTrivyCollector,
            )

            base = Path(fixtures_dir)
            self.kyverno = FixtureKyvernoCollector(base)
            self.trivy = FixtureTrivyCollector(base)
            self.kubebench = FixtureKubeBenchCollector(base)
            return

        self.kyverno = KyvernoCollector(k8s_client)
        self.trivy = TrivyCollector(k8s_client)
        self.kubebench = KubeBenchCollector(k8s_client)

    async def collect_all(self, namespace: Optional[str] = None) -> CollectionResult:
        """
        Thu thập compliance data từ tất cả sources song song.

        Args:
            namespace: Filter namespace (None = tất cả namespaces).
                       kube-bench luôn cluster-wide.

        Returns:
            CollectionResult: findings đã deduplicate + trạng thái từng nguồn
            (ok / empty / error). Một nguồn lỗi không dừng các nguồn khác, nhưng
            được ghi lại để scorer không coi thiếu dữ liệu là 100 điểm (audit 5.2).
        """
        logger.info("Starting compliance collection (namespace=%s)", namespace or "all")

        results = await asyncio.gather(
            self.kyverno.collect_result(namespace),
            self.trivy.collect_result(namespace),
            self.kubebench.collect_result(),  # kube-bench always cluster-wide
        )
        sources = {r.source: r for r in results}

        all_findings: list[RawFinding] = []
        for r in results:
            if r.status == SourceStatus.ERROR:
                logger.error("Collector %s failed: %s", r.source, r.error)
            else:
                logger.info(
                    "Collected %d findings from %s (%d reports, status=%s)",
                    len(r.findings), r.source, r.reports, r.status.value,
                )
            all_findings.extend(r.findings)

        deduped = self._deduplicate(all_findings)
        logger.info(
            "Aggregation complete: %d raw → %d deduplicated findings",
            len(all_findings),
            len(deduped),
        )
        return CollectionResult(findings=deduped, sources=sources, workloads=await self._workload_specs(namespace))

    async def _workload_specs(self, namespace: Optional[str]) -> dict[WorkloadKey, dict[str, Any]]:
        if self._fixtures_dir:
            from pathlib import Path

            from app.collector.fixtures import fixture_workload_specs

            return fixture_workload_specs(Path(self._fixtures_dir), namespace)
        return await collect_workload_specs(self._k8s_client, namespace) if self._k8s_client else {}

    def _deduplicate(self, findings: list[RawFinding]) -> list[RawFinding]:
        """
        Loại bỏ duplicate findings dựa trên content hash.

        Kyverno có thể tạo nhiều PolicyReport cho cùng resource/policy
        (e.g., mỗi lần scan → tạo mới). Giữ entry đầu tiên.
        """
        seen_hashes: set[str] = set()
        unique: list[RawFinding] = []

        for finding in findings:
            key = self._compute_dedup_key(finding)
            if key not in seen_hashes:
                seen_hashes.add(key)
                unique.append(finding)

        return unique

    def _compute_dedup_key(self, finding: RawFinding) -> str:
        """Tính dedup key từ các trường phân biệt finding."""
        data = finding.raw_data

        # Source-specific key components
        if finding.source == "kyverno":
            key_str = f"kyverno:{data.get('policy', '')}:{data.get('rule', '')}:{data.get('resource_kind', '')}:{data.get('resource_name', '')}:{data.get('resource_namespace', '')}"
        elif finding.source == "trivy" and "check_level" in data:
            # Check theo image: một check mỗi mức cho mỗi container của resource
            key_str = (
                f"trivy-check:{data.get('check_level', '')}"
                f":{data.get('resource_namespace', '')}"
                f":{data.get('resource_kind', '')}"
                f":{data.get('resource_name', '')}"
                f":{data.get('container_name', '')}"
            )
        elif finding.source == "trivy":
            # Cùng CVE có thể xuất hiện ở nhiều namespace/container/package khác nhau;
            # thiếu thành phần nào thì các finding khác nhau bị gộp nhầm.
            key_str = (
                f"trivy:{data.get('vulnerability_id', '')}"
                f":{data.get('resource_namespace', '')}"
                f":{data.get('resource_kind', '')}"
                f":{data.get('resource_name', '')}"
                f":{data.get('container_name', '')}"
                f":{data.get('package', '')}"
                f":{data.get('installed_version', '')}"
            )
        else:  # kube-bench
            key_str = f"kube-bench:{data.get('test_number', '')}"

        return hashlib.md5(key_str.encode()).hexdigest()  # noqa: S324 — dedup only, not security

    async def health_check(self) -> dict[str, bool]:
        """Kiểm tra health của tất cả collectors."""
        results = await asyncio.gather(
            self.kyverno.health_check(),
            self.trivy.health_check(),
            self.kubebench.health_check(),
            return_exceptions=True,
        )
        names = ["kyverno", "trivy", "kube-bench"]
        return {n: (r is True) for n, r in zip(names, results)}
