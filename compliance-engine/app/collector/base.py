"""
BaseCollector — Abstract base class cho tất cả compliance data collectors.

Mỗi collector (Kyverno, Trivy, kube-bench) implement `_collect()` để
ComplianceAggregator có thể orchestrate đồng nhất.

Audit 5.2: collector KHÔNG nuốt lỗi. `_collect()` raise khi nguồn lỗi (API lỗi,
thiếu quyền, CRD chưa cài); `collect_result()` chuyển thành SourceResult có
status ok / empty / error để scorer phân biệt "không có vi phạm" với "không có
dữ liệu".

Lỗi tạm thời của API server (429 Too Many Requests, 503 Service Unavailable)
được thử lại có giới hạn, tôn trọng `Retry-After`. Lab 2026-12-07: API server
EKS trả 429 "storage is (re)initializing" (Retry-After: 1) khi Kyverno đọc
ClusterPolicyReport, collector bỏ cuộc và cả scan bị ghi valid=false. Hết lượt
thử thì vẫn là `error` như trước — không bao giờ biến lỗi thành "0 finding".
"""

from __future__ import annotations

import asyncio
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

# Thử lại khi API server báo quá tải / chưa sẵn sàng. Các collector chỉ đọc
# (list/get), nên gọi lại `_collect()` không có tác dụng phụ.
RETRYABLE_STATUS: frozenset[int] = frozenset({429, 503})
# 1 lần đầu + 3 lần thử lại. Không có Retry-After: chờ 1, 2, 4 giây (tổng 7 s,
# ngắn so với chu kỳ scan 30 phút và đủ cho lỗi thoáng qua như ở lab).
MAX_ATTEMPTS: int = 4
BACKOFF_BASE_SECONDS: float = 1.0
# Không chờ quá lâu dù server yêu cầu: scan chạy nền nhưng không được treo.
MAX_RETRY_DELAY_SECONDS: float = 10.0


def _header(exc: BaseException, name: str) -> Optional[str]:
    headers = getattr(exc, "headers", None)
    if not headers:
        return None
    for key, value in headers.items():
        if str(key).lower() == name.lower():
            return str(value)
    return None


def retry_delay(exc: BaseException, attempt: int) -> Optional[float]:
    """
    Số giây chờ trước lần thử kế tiếp, hoặc None nếu không thử lại.

    `attempt` là số lần đã gọi (1 = lần đầu). Chỉ thử lại 429/503 của API server;
    lỗi khác (403 thiếu quyền, 404 CRD thiếu, lỗi kết nối, JSON hỏng) báo ngay.
    """
    if getattr(exc, "status", None) not in RETRYABLE_STATUS or attempt >= MAX_ATTEMPTS:
        return None
    retry_after = _header(exc, "Retry-After")
    try:
        delay = float(retry_after) if retry_after is not None else None
    except ValueError:  # Retry-After dạng HTTP-date: không dùng, theo backoff
        delay = None
    if delay is None:
        delay = BACKOFF_BASE_SECONDS * 2 ** (attempt - 1)
    return min(max(delay, 0.0), MAX_RETRY_DELAY_SECONDS)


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
    attempts: int = 1

    def summary(self) -> dict:
        """Dạng lưu vào ScanRecord.source_status / trả qua API."""
        return {
            "status": self.status.value,
            "reports": self.reports,
            "findings": len(self.findings),
            "error": self.error,
            "attempts": self.attempts,
        }


class BaseCollector(ABC):
    """Abstract collector interface."""

    source_name: str = ""
    # Tách ra để test thay bằng hàm không chờ
    _sleep = staticmethod(asyncio.sleep)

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
        """Thu thập kèm trạng thái nguồn; không raise. Thử lại 429/503 có giới hạn."""
        attempt = 0
        while True:
            attempt += 1
            try:
                out = await self._collect(namespace)
                break
            except Exception as e:  # noqa: BLE001 — mọi lỗi nguồn đều phải được báo, không nuốt
                delay = retry_delay(e, attempt)
                if delay is not None:
                    self.logger.warning(
                        "%s collector: API server returned %s, retry %d/%d in %.1fs",
                        self.source_name,
                        getattr(e, "status", "?"),
                        attempt,
                        MAX_ATTEMPTS - 1,
                        delay,
                    )
                    await self._sleep(delay)
                    continue
                msg = f"{type(e).__name__}: {e}"
                if attempt > 1:
                    msg = f"after {attempt} attempts: {msg}"
                self.logger.error("%s collector failed: %s", self.source_name, msg, exc_info=True)
                return SourceResult(
                    source=self.source_name, status=SourceStatus.ERROR, error=msg[:500], attempts=attempt
                )
        if attempt > 1:
            self.logger.info("%s collector succeeded after %d attempts", self.source_name, attempt)
        status = SourceStatus.OK if out.reports > 0 else SourceStatus.EMPTY
        return SourceResult(
            source=self.source_name,
            status=status,
            findings=out.findings,
            reports=out.reports,
            covered=out.covered,
            attempts=attempt,
        )

    async def health_check(self) -> bool:
        """Kết nối được tới nguồn (không lỗi)."""
        result = await self.collect_result(namespace="default")
        return result.status != SourceStatus.ERROR
