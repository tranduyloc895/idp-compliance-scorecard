"""
Score models — Pydantic + SQLAlchemy.

Kết quả scoring sau khi aggregate tất cả findings.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.finding import ComplianceCategory


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class Classification(str, Enum):
    """Phân loại tổng thể compliance score."""

    EXCELLENT = "excellent"  # 90–100  🟢  Best practice level
    GOOD = "good"  # 75–89   🔵  Production ready
    FAIR = "fair"  # 60–74   🟡  Needs improvement
    POOR = "poor"  # <60     🔴  High risk


class ScoreScope(str, Enum):
    """Đơn vị chấm điểm (audit 5.3)."""

    CLUSTER = "cluster"  # toàn cluster: mọi finding (scan không lọc namespace)
    NAMESPACE = "namespace"  # finding namespaced của 1 namespace (không gồm kube-bench)
    WORKLOAD = "workload"  # 1 workload (Deployment/StatefulSet/...) — so sánh A/B/C
    INFRASTRUCTURE = "infrastructure"  # kube-bench + ClusterPolicyReport (cluster-scoped)


class DomainStatus(str, Enum):
    """Trạng thái dữ liệu của 1 domain (audit 5.2)."""

    OK = "ok"  # có dữ liệu từ đủ nguồn bắt buộc → có điểm
    MISSING = "missing"  # nguồn bắt buộc không có dữ liệu cho phạm vi này
    ERROR = "error"  # nguồn bắt buộc lỗi khi thu thập
    NOT_APPLICABLE = "not_applicable"  # domain không áp dụng cho phạm vi này


class SourceState(str, Enum):
    """Trạng thái 1 nguồn dữ liệu đối với 1 phạm vi chấm điểm."""

    OK = "ok"
    MISSING = "missing"
    ERROR = "error"


# ---------------------------------------------------------------------------
# Pydantic — in-memory / API response models
# ---------------------------------------------------------------------------


class DomainScore(BaseModel):
    """Score của một compliance domain."""

    domain: ComplianceCategory
    status: DomainStatus = DomainStatus.OK
    score: Optional[float] = Field(
        ..., ge=0.0, le=100.0, description="0-100 domain score; None khi status khác ok"
    )
    weight: float = Field(..., ge=0.0, le=1.0, description="Domain weight in overall score")

    # Counters
    total_checks: int = Field(0, ge=0)
    passed: int = Field(0, ge=0)
    failed: int = Field(0, ge=0)
    warned: int = Field(0, ge=0)

    # Severity breakdown (failed only)
    critical_count: int = Field(0, ge=0)
    high_count: int = Field(0, ge=0)
    medium_count: int = Field(0, ge=0)
    low_count: int = Field(0, ge=0)

    @property
    def pass_rate(self) -> Optional[float]:
        if self.total_checks == 0:
            return None  # không có check nào → không có tỉ lệ (audit 5.2)
        return round(self.passed / self.total_checks * 100, 2)


class ScoreResult(BaseModel):
    """Full scoring result cho một scan."""

    scan_id: int
    # None khi không domain nào có dữ liệu (audit 5.2: thiếu dữ liệu ≠ 100 điểm)
    overall_score: Optional[float] = Field(..., ge=0.0, le=100.0)
    classification: Optional[Classification]

    domains: list[DomainScore]

    # Scan context
    scanned_at: datetime = Field(default_factory=datetime.utcnow)
    namespace: Optional[str] = None  # None = cluster-wide / infrastructure
    scope: ScoreScope = ScoreScope.CLUSTER
    workload_kind: Optional[str] = None  # chỉ có khi scope = workload
    workload_name: Optional[str] = None

    # Độ phủ dữ liệu: Σ weight domain ok / Σ weight domain áp dụng (0–1)
    coverage: float = Field(0.0, ge=0.0, le=1.0)
    # True khi mọi domain áp dụng đều có dữ liệu (coverage = 1)
    valid: bool = False
    # Trạng thái các nguồn bắt buộc của phạm vi này
    sources: dict[str, SourceState] = Field(default_factory=dict)
    # Số finding theo nguồn trong phạm vi (đối chiếu khi đọc điểm)
    source_counts: dict[str, int] = Field(default_factory=dict)

    # Summary
    total_findings: int = Field(0, ge=0)
    total_passed: int = Field(0, ge=0)
    total_failed: int = Field(0, ge=0)

    # Penalty summary
    critical_violations: int = Field(0, ge=0)
    high_violations: int = Field(0, ge=0)

    def get_domain(self, category: ComplianceCategory) -> Optional[DomainScore]:
        """Lookup domain score by category."""
        for d in self.domains:
            if d.domain == category:
                return d
        return None


# ---------------------------------------------------------------------------
# SQLAlchemy ORM
# ---------------------------------------------------------------------------


class ScoreRecord(Base):
    """ORM model để persist ScoreResult vào PostgreSQL."""

    __tablename__ = "scores"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scan_id = Column(Integer, ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True)

    overall_score = Column(Float, nullable=True)
    classification = Column(String(20), nullable=True)

    # Domain scores stored as JSON blob
    domain_scores = Column(JSON, nullable=False)  # list[dict] serialized

    namespace = Column(String(255), nullable=True, index=True)
    scanned_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Audit 5.3: đơn vị chấm điểm. NULL = bản ghi cũ (trước khi có scope).
    scope = Column(String(20), nullable=True, index=True)
    workload_kind = Column(String(100), nullable=True)
    workload_name = Column(String(255), nullable=True, index=True)

    # Audit 5.2: độ phủ dữ liệu
    coverage = Column(Float, nullable=True)
    valid = Column(Boolean, nullable=True)
    sources = Column(JSON, nullable=True)
    source_counts = Column(JSON, nullable=True)

    # Summary counters (denormalized for quick querying)
    total_findings = Column(Integer, default=0)
    total_passed = Column(Integer, default=0)
    total_failed = Column(Integer, default=0)
    critical_violations = Column(Integer, default=0)
    high_violations = Column(Integer, default=0)

    scan = relationship("ScanRecord", back_populates="scores")

    @classmethod
    def from_score_result(cls, r: ScoreResult) -> "ScoreRecord":
        return cls(
            scan_id=r.scan_id,
            overall_score=r.overall_score,
            classification=r.classification.value if r.classification else None,
            domain_scores=[d.model_dump(mode="json") for d in r.domains],
            namespace=r.namespace,
            scanned_at=r.scanned_at,
            scope=r.scope.value,
            workload_kind=r.workload_kind,
            workload_name=r.workload_name,
            coverage=r.coverage,
            valid=r.valid,
            sources={k: v.value for k, v in r.sources.items()},
            source_counts=r.source_counts,
            total_findings=r.total_findings,
            total_passed=r.total_passed,
            total_failed=r.total_failed,
            critical_violations=r.critical_violations,
            high_violations=r.high_violations,
        )

    def to_score_result(self) -> ScoreResult:
        """Reconstruct Pydantic model từ ORM record."""
        domains = [DomainScore(**d) for d in self.domain_scores]
        return ScoreResult(
            scan_id=self.scan_id,
            overall_score=self.overall_score,
            classification=Classification(self.classification) if self.classification else None,
            domains=domains,
            scanned_at=self.scanned_at,
            namespace=self.namespace,
            scope=ScoreScope(self.scope) if self.scope else (
                ScoreScope.NAMESPACE if self.namespace else ScoreScope.CLUSTER
            ),
            workload_kind=self.workload_kind,
            workload_name=self.workload_name,
            coverage=self.coverage or 0.0,
            valid=bool(self.valid),
            sources=self.sources or {},
            source_counts=self.source_counts or {},
            total_findings=self.total_findings or 0,
            total_passed=self.total_passed or 0,
            total_failed=self.total_failed or 0,
            critical_violations=self.critical_violations or 0,
            high_violations=self.high_violations or 0,
        )
