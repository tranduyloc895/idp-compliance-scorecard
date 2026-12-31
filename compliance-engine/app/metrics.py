"""
Số liệu Prometheus của Compliance Engine (GET /metrics).

Tiến trình uvicorn chạy một worker nên dùng registry mặc định. Gauge điểm số được ghi
sau mỗi lần quét, vì vậy chỉ có giá trị từ lần quét đầu tiên sau khi Pod khởi động.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from prometheus_client import Counter, Gauge, Histogram

if TYPE_CHECKING:
    from app.collector.base import SourceResult
    from app.models.score import ScoreResult

SCANS = Counter("compliance_scans", "Số lần quét theo kết quả", ["result"])  # valid | invalid | failed
SCAN_DURATION = Histogram(
    "compliance_scan_duration_seconds",
    "Thời gian một lần quét, từ lúc đọc nguồn tới lúc lưu xong",
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)
LAST_SCAN = Gauge("compliance_last_scan_timestamp_seconds", "Thời điểm quét xong gần nhất")
SOURCE_UP = Gauge("compliance_source_up", "1 khi nguồn có dữ liệu ở lần quét gần nhất", ["source"])
SCORE = Gauge(
    "compliance_score", "Điểm tuân thủ hợp lệ gần nhất (0-100)", ["scope", "workload_namespace", "workload"]
)
FAILED_CHECKS = Gauge(
    "compliance_failed_checks", "Số phép kiểm tra không đạt trên toàn cụm", ["severity"]
)

AI_REQUESTS = Counter(
    "compliance_ai_requests", "Số lần gọi Gemini", ["operation", "result"]
)  # result: ok | withheld | error
AI_CACHE_HITS = Counter("compliance_ai_cache_hits", "Khuyến nghị AI lấy từ bản lưu tạm", ["operation"])
AI_DURATION = Histogram(
    "compliance_ai_request_duration_seconds",
    "Độ trễ của lần gọi Gemini",
    ["operation"],
    buckets=(0.5, 1, 2, 3, 5, 8, 13, 21, 34, 60),
)
AI_TOKENS = Counter("compliance_ai_tokens", "Số token", ["direction"])  # input | output
AI_COST = Counter("compliance_ai_cost_usd", "Chi phí ước tính theo bảng giá công bố")


def record_scan(
    *,
    valid: bool,
    duration_s: float,
    finished_at: float,
    scores: list[ScoreResult],
    sources: dict[str, SourceResult],
) -> None:
    SCANS.labels(result="valid" if valid else "invalid").inc()
    SCAN_DURATION.observe(duration_s)
    LAST_SCAN.set(finished_at)
    for name, src in sources.items():
        SOURCE_UP.labels(source=name).set(1 if src.status.value == "ok" else 0)

    cluster = next((s for s in scores if s.scope.value == "cluster"), None)
    if cluster is not None:
        # Lần quét toàn cụm phủ mọi workload: xóa nhãn của workload đã gỡ khỏi cụm.
        SCORE.clear()
        for level in ("critical", "high", "medium", "low"):
            FAILED_CHECKS.labels(severity=level).set(sum(getattr(d, f"{level}_count") for d in cluster.domains))
    for s in scores:
        labels = (s.scope.value, s.namespace or "", s.workload_name or "")
        if s.valid and s.overall_score is not None:
            SCORE.labels(*labels).set(s.overall_score)
        else:
            _forget(SCORE, labels)


def record_scan_failure(duration_s: float) -> None:
    SCANS.labels(result="failed").inc()
    SCAN_DURATION.observe(duration_s)


def record_ai_call(
    operation: str,
    result: str,
    latency_ms: float,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: float | None = 0.0,
) -> None:
    AI_REQUESTS.labels(operation=operation, result=result).inc()
    AI_DURATION.labels(operation=operation).observe(latency_ms / 1000)
    AI_TOKENS.labels(direction="input").inc(input_tokens)
    AI_TOKENS.labels(direction="output").inc(output_tokens)
    AI_COST.inc(cost_usd or 0.0)


def _forget(gauge: Gauge, labels: tuple[str, ...]) -> None:
    try:
        gauge.remove(*labels)
    except KeyError:
        pass
