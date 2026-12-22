"""
Recommendation models — Rule-based và AI-generated.

Persists latency, model, token usage, estimated cost, scan_id, and error
vào bảng `recommendations` (RecommendationRecord) phục vụ thực nghiệm khóa luận.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String, Text

from app.database import Base

# ---------------------------------------------------------------------------
# Pydantic — in-memory / API response models
# ---------------------------------------------------------------------------


class RuleRecommendation(BaseModel):
    """
    Recommendation được sinh bởi rule-based engine.
    Deterministic, nhanh (<1ms), coverage 30 rules.
    """

    finding_id: str
    rule_id: str  # e.g. "WS-001"
    title: str
    fix_description: str
    yaml_fix: str  # Rendered YAML fix
    reference: str  # CIS Benchmark / NIST / NSA reference
    generated_at: datetime = Field(default_factory=datetime.utcnow)


class AIRecommendation(BaseModel):
    """
    Recommendation được sinh bởi Gemini API với structured output (JSON mode).

    Dùng cho 2 strategies so sánh:
    - basic: prompt đơn giản, không có context bổ sung
    - context_enriched: có workload metadata + CIS/NSA/EKS context
    """

    finding_id: str
    strategy_used: Literal["basic", "context_enriched"] = "context_enriched"
    model: str = "gemini-3.5-flash-lite"

    # AI-generated content (structured output fields)
    root_cause: str
    yaml_fix: str  # Drop-in YAML, copy-paste ready
    impact_if_unfixed: str
    cis_references: list[str] = Field(default_factory=list)  # ["5.2.7", "5.2.9"]
    urgency: Literal["immediate", "soon", "low"] = "soon"
    confidence: float = Field(0.0, ge=0.0, le=1.0, description="AI confidence score 0-1")

    generated_at: datetime = Field(default_factory=datetime.utcnow)
    latency_ms: float | None = None  # Latency đo cho thực nghiệm
    input_tokens: int = Field(default=0, ge=0, description="Prompt tokens sent to LLM")
    output_tokens: int = Field(
        default=0,
        ge=0,
        description="Output + thinking tokens billed by LLM",
    )
    estimated_cost_usd: float = Field(
        default=0.0,
        ge=0.0,
        description="Estimated API cost in USD for this call",
    )


# ---------------------------------------------------------------------------
# SQLAlchemy ORM — persist recommendations
# ---------------------------------------------------------------------------


class RecommendationRecord(Base):
    """ORM model lưu recommendations (cả rule-based và AI, kể cả lỗi) vào PostgreSQL."""

    __tablename__ = "recommendations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    finding_id = Column(String(255), nullable=False, index=True)
    scan_id = Column(Integer, ForeignKey("scans.id", ondelete="CASCADE"), nullable=True, index=True)

    rec_type = Column(String(20), nullable=False, index=True)  # "rule" | "ai"
    rule_id = Column(String(50), nullable=True)  # Rule-based ID (e.g. "WS-001")
    strategy = Column(String(30), nullable=True)  # "basic" | "context_enriched" (AI only)
    model = Column(String(100), nullable=True)  # AI model name

    title = Column(String(500), nullable=True)
    fix_description = Column(Text, nullable=True)
    yaml_fix = Column(Text, nullable=True)
    reference = Column(String(500), nullable=True)

    # AI-specific
    root_cause = Column(Text, nullable=True)
    impact_if_unfixed = Column(Text, nullable=True)
    cis_references = Column(JSON, nullable=True)  # list[str]
    urgency = Column(String(20), nullable=True)
    confidence = Column(Float, nullable=True)

    # Telemetry cho thực nghiệm (rule và AI)
    latency_ms = Column(Float, nullable=True)
    input_tokens = Column(Integer, nullable=True, default=0)
    output_tokens = Column(Integer, nullable=True, default=0)
    estimated_cost_usd = Column(Float, nullable=True, default=0.0)
    error = Column(Text, nullable=True)

    generated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
