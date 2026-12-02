"""
BaseCollector — Abstract base class cho tất cả compliance data collectors.

Mỗi collector (Kyverno, Trivy, kube-bench) implement `_collect()` để
ComplianceAggregator có thể orchestrate đồng nhất.

Audit 5.2: collector KHÔNG nuốt lỗi. `_collect()` raise khi nguồn lỗi (API lỗi,
thiếu quyền, CRD chưa cài); `collect_result()` chuyển thành SourceResult có
status ok / empty / error để scorer phân biệt "không có vi phạm" với "không có
dữ liệu".
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from kubernetes_asyncio.client import ApiClient

from app.models.finding import RawFinding

logger = logging.getLogger(__name__)

# (namespace, kind, name) của resource mà nguồn có report
ResourceKey = tuple[str, str, str]


class SourceStatus(str, Enum):
    OK = "ok"  # đọc được ≥ 1 report
    EMPTY = "empty"  # gọi thành công nhưng không có report / dữ liệu
    ERROR = "error"  # lỗi khi đọc (API, quyền, CRD thiếu, JSON hỏng)


@dataclass
class CollectorOutput:
    findings: list[RawFinding] = field(default_factory=list)
    reports: int = 0
    covered: set[ResourceKey] = field(default_factory=set)


@dataclass
class SourceResult:
    source: str
    status: SourceStatus
    findings: list[RawFinding] = field(default_factory=list)
    reports: int = 0
    covered: set[ResourceKey] = field(default_factory=set)
    error: Optional[str] = None

    def summary(self) -> dict:
        """Dạng lưu vào ScanRecord.source_status / trả qua API."""
        return {
            "status": self.status.value,
            "reports": self.reports,
            "findings": len(self.findings),
            "error": self.error,
        }


class BaseCollector(ABC):
    """Abstract collector interface."""

    source_name: str = ""

    def __init__(self, k8s_client: ApiClient) -> None:
        self.k8s_client = k8s_client
        self.logger = logging.getLogger(self.__class__.__name__)

    @abstractmethod
    async def _collect(self, namespace: Optional[str] = None) -> CollectorOutput:
        """Đọc dữ liệu nguồn. Raise khi nguồn lỗi — không trả list rỗng thay lỗi."""
        ...

    async def collect(self, namespace: Optional[str] = None) -> list[RawFinding]:
        """Raw findings chưa qua normalizer. Raise nếu nguồn lỗi."""
        return (await self._collect(namespace)).findings

    async def collect_result(self, namespace: Optional[str] = None) -> SourceResult:
        """Thu thập kèm trạng thái nguồn; không raise."""
        try:
            out = await self._collect(namespace)
        except Exception as e:  # noqa: BLE001 — mọi lỗi nguồn đều phải được báo, không nuốt
            msg = f"{type(e).__name__}: {e}"
            self.logger.error("%s collector failed: %s", self.source_name, msg, exc_info=True)
            return SourceResult(source=self.source_name, status=SourceStatus.ERROR, error=msg[:500])
        status = SourceStatus.OK if out.reports > 0 else SourceStatus.EMPTY
        return SourceResult(
            source=self.source_name,
            status=status,
            findings=out.findings,
            reports=out.reports,
            covered=out.covered,
        )

    async def health_check(self) -> bool:
        """Kết nối được tới nguồn (không lỗi)."""
        result = await self.collect_result(namespace="default")
        return result.status != SourceStatus.ERROR
