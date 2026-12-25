"""
AI Analysis Routes — Part 2 of Compliance Dashboard implementation.

Endpoints:
  GET  /api/v1/ai/summary           — AI executive security summary (cluster-wide, cached by scan_id)
  GET  /api/v1/ai/remediation-plan  — AI-generated prioritized fix plan (cluster-wide, cached by scan_id)
  POST /api/v1/ai/batch-analyze     — Batch AI recommendation for multiple findings

All endpoints require AI recommender to be initialized (GEMINI_API_KEY set).
AI Summary & Remediation Plan always target the latest completed cluster-wide scan
(`scans.namespace_filter IS NULL`, `scope=cluster`) and use v2 Redis cache prefixes (audit 5.4).
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.models.ai_summary import AISummary, AISummaryRecord, RemediationPlan
from app.models.finding import FindingRecord, UnifiedComplianceFinding
from app.models.recommendation import RecommendationRecord
from app.models.scan import ScanRecord
from app.models.score import ScoreRecord, ScoreResult, ScoreScope

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["AI Analysis"])

_CLUSTER_SCORE_COND = or_(
    ScoreRecord.scope == ScoreScope.CLUSTER.value,
    and_(ScoreRecord.scope.is_(None), ScoreRecord.namespace.is_(None)),
)

_NO_CLUSTER_SCAN_DETAIL = (
    "No completed cluster-wide scan found. Run a cluster-wide scan (POST /api/v1/scans with body {}) first."
)


# ---------------------------------------------------------------------------
# Request/Response Schemas
# ---------------------------------------------------------------------------


class BatchAnalyzeRequest(BaseModel):
    finding_ids: list[str] = Field(..., min_length=1, max_length=50)
    strategy: str = Field(default="context_enriched", pattern="^(basic|context_enriched)$")
    scan_id: int | None = Field(
        default=None,
        description="Optional scan_id; defaults to latest completed cluster-wide scan",
    )


class BatchAnalyzeResponse(BaseModel):
    results: list[dict] = []
    successful: int = 0
    failed: int = 0
    total_latency_ms: float = 0.0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_recommender(request: Request):
    rec = getattr(request.app.state, "ai_recommender", None)
    if rec is None:
        raise HTTPException(
            status_code=503,
            detail="AI Recommender not available. Set GEMINI_API_KEY to enable AI features.",
        )
    return rec


async def _get_latest_completed_cluster_scan_id(db: AsyncSession) -> int | None:
    """
    Trả `id` của scan toàn cụm (`namespace_filter IS NULL`) hoàn thành gần nhất,
    hoặc None nếu chưa có scan toàn cụm nào.
    """
    result = await db.execute(
        select(ScanRecord.id)
        .where(
            ScanRecord.status == "completed",
            ScanRecord.namespace_filter.is_(None),
        )
        .order_by(desc(ScanRecord.id))
        .limit(1)
    )
    scan_id = result.scalar_one_or_none()
    return scan_id if isinstance(scan_id, int) else None


async def _load_findings_for_scan(db: AsyncSession, scan_id: int) -> list[UnifiedComplianceFinding]:
    """Load toàn bộ findings của một `scan_id` cụ thể theo thứ tự DB ổn định."""
    result = await db.execute(
        select(FindingRecord)
        .where(FindingRecord.scan_id == scan_id)
        .order_by(FindingRecord.id)
    )
    records = result.scalars().all()
    return [r.to_unified() for r in records]


async def _load_cluster_score_for_scan(db: AsyncSession, scan_id: int) -> ScoreResult | None:
    """Load điểm `scope=cluster` của đúng `scan_id` toàn cụm đó."""
    result = await db.execute(
        select(ScoreRecord)
        .where(
            ScoreRecord.scan_id == scan_id,
            _CLUSTER_SCORE_COND,
        )
        .order_by(desc(ScoreRecord.id))
        .limit(1)
    )
    record = result.scalar_one_or_none()
    if not record:
        return None
    return record.to_score_result()


async def _compute_cluster_trend(
    db: AsyncSession,
) -> Literal["improving", "stable", "declining"] | None:
    """
    Tính xu hướng từ 2 scan toàn cụm hợp lệ (`valid=true`, có `overall_score`) gần nhất.
    Trả `None` khi chưa đủ 2 scan toàn cụm hợp lệ.
    """
    result = await db.execute(
        select(ScoreRecord)
        .join(ScanRecord, ScoreRecord.scan_id == ScanRecord.id)
        .where(
            ScanRecord.status == "completed",
            ScanRecord.namespace_filter.is_(None),
            _CLUSTER_SCORE_COND,
            ScoreRecord.valid.is_(True),
            ScoreRecord.overall_score.is_not(None),
        )
        .order_by(desc(ScoreRecord.scanned_at), desc(ScoreRecord.id))
        .limit(2)
    )
    records = list(result.scalars().all())
    if len(records) < 2:
        return None
    latest_score = records[0].overall_score
    prev_score = records[1].overall_score
    if latest_score is None or prev_score is None:
        return None
    delta = float(latest_score) - float(prev_score)
    if delta >= 0.1:
        return "improving"
    if delta <= -0.1:
        return "declining"
    return "stable"


def _summary_cache_key(scan_id: int) -> str:
    return f"ai:v2:summary:scan:{scan_id}"


def _plan_cache_key(scan_id: int) -> str:
    return f"ai:v2:remediation-plan:scan:{scan_id}"


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/summary", response_model=AISummary, summary="AI Executive Security Summary")
async def get_ai_summary(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Generate (or fetch cached) AI executive summary cho scan toàn cụm gần nhất.

    - Luôn chọn scan toàn cụm (`scans.namespace_filter IS NULL`), lấy finding & điểm `scope=cluster` cùng `scan_id`.
    - Cache key v2 theo `scan_id`: `ai:v2:summary:scan:{scan_id}` (TTL 30 phút).
    - Server tự điền `generated_at` và `trend_prediction` (từ 2 scan toàn cụm hợp lệ gần nhất).
    """
    cache = getattr(request.app.state, "cache", None)
    scan_id = await _get_latest_completed_cluster_scan_id(db)
    if scan_id is None:
        raise HTTPException(status_code=404, detail=_NO_CLUSTER_SCAN_DETAIL)

    if cache:
        cached = await cache.get_json(_summary_cache_key(scan_id))
        if cached:
            logger.info("AI summary served from cache: scan_id=%d", scan_id)
            return AISummary.model_validate(cached)

    score = await _load_cluster_score_for_scan(db, scan_id)
    if score is None:
        raise HTTPException(
            status_code=404,
            detail=f"No cluster-wide score data found for scan {scan_id}.",
        )

    findings = await _load_findings_for_scan(db, scan_id)
    if not findings:
        raise HTTPException(
            status_code=404,
            detail=f"No findings found for cluster-wide scan {scan_id}.",
        )

    recommender = _get_recommender(request)
    trend = await _compute_cluster_trend(db) if score.valid else None
    summary = await recommender.generate_summary(
        findings,
        score,
        trend_prediction=trend,
    )

    try:
        record = AISummaryRecord(
            scan_id=scan_id,
            strategy="executive_summary",
            model=summary.model or getattr(recommender, "model", None),
            summary_json=summary.model_dump(mode="json"),
            latency_ms=summary.latency_ms,
            input_tokens=summary.input_tokens,
            output_tokens=summary.output_tokens,
            estimated_cost_usd=summary.estimated_cost_usd,
        )
        db.add(record)
        await db.commit()
    except Exception as e:
        logger.warning("Failed to persist AI summary: %s", e)

    if cache:
        try:
            await cache.set_json(_summary_cache_key(scan_id), summary.model_dump(mode="json"), ttl=1800)
        except Exception as e:
            logger.warning("Failed to cache AI summary: %s", e)

    return summary


@router.get(
    "/remediation-plan",
    response_model=RemediationPlan,
    summary="AI Remediation Plan",
)
async def get_remediation_plan(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Generate AI-prioritized remediation plan cho scan toàn cụm gần nhất.

    Cache key v2 theo `scan_id`: `ai:v2:remediation-plan:scan:{scan_id}` (TTL 30 phút).
    """
    cache = getattr(request.app.state, "cache", None)
    scan_id = await _get_latest_completed_cluster_scan_id(db)
    if scan_id is None:
        raise HTTPException(status_code=404, detail=_NO_CLUSTER_SCAN_DETAIL)

    if cache:
        cached = await cache.get_json(_plan_cache_key(scan_id))
        if cached:
            logger.info("Remediation plan served from cache: scan_id=%d", scan_id)
            return RemediationPlan.model_validate(cached)

    score = await _load_cluster_score_for_scan(db, scan_id)
    if score is None:
        raise HTTPException(
            status_code=404,
            detail=f"No cluster-wide score data found for scan {scan_id}.",
        )

    findings = await _load_findings_for_scan(db, scan_id)
    if not findings:
        raise HTTPException(
            status_code=404,
            detail=f"No findings found for cluster-wide scan {scan_id}.",
        )

    recommender = _get_recommender(request)
    plan = await recommender.generate_remediation_plan(findings, score_result=score)

    if cache:
        try:
            await cache.set_json(_plan_cache_key(scan_id), plan.model_dump(mode="json"), ttl=1800)
        except Exception as e:
            logger.warning("Failed to cache remediation plan: %s", e)

    return plan


@router.post(
    "/batch-analyze",
    response_model=BatchAnalyzeResponse,
    summary="Batch AI Recommendation",
)
async def batch_analyze(
    body: BatchAnalyzeRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Batch AI recommendation for multiple finding IDs.
    Khi thiếu `scan_id`, luôn chọn scan toàn cụm hoàn thành mới nhất (tránh lấy nhầm scan lẻ
    theo namespace hoặc quét trùng lặp qua mọi scan lịch sử).
    """
    target_scan_id = body.scan_id
    if target_scan_id is None:
        target_scan_id = await _get_latest_completed_cluster_scan_id(db)
        if target_scan_id is None:
            raise HTTPException(
                status_code=404,
                detail="No completed cluster-wide scan found. Provide scan_id or run a cluster-wide scan first.",
            )

    stmt = select(FindingRecord).where(
        FindingRecord.finding_id.in_(body.finding_ids),
        FindingRecord.scan_id == target_scan_id,
    )

    result = await db.execute(stmt)
    records = result.scalars().all()
    if not records:
        raise HTTPException(status_code=404, detail="No findings found for given IDs.")

    recommender = _get_recommender(request)
    pairs = [(r, r.to_unified()) for r in records]

    async def _run_one(rec_row: FindingRecord, uf: UnifiedComplianceFinding):
        t0 = time.perf_counter()
        try:
            ai_out = await recommender.recommend(uf, strategy=body.strategy)
            return rec_row, uf, ai_out, None, ai_out.latency_ms
        except Exception as exc:
            return rec_row, uf, None, str(exc)[:1000], round((time.perf_counter() - t0) * 1000.0, 2)

    raw_results = await asyncio.gather(*(_run_one(row, uf) for row, uf in pairs))

    ai_results = []
    successful = 0
    failed = 0
    total_latency = 0.0

    for row, uf, ai_out, err, lat in raw_results:
        if err is not None or ai_out is None:
            failed += 1
            logger.warning("Batch analyze item failed (%s): %s", uf.finding_id, err)
            db.add(
                RecommendationRecord(
                    finding_id=uf.finding_id,
                    scan_id=row.scan_id,
                    rec_type="ai",
                    strategy=body.strategy,
                    model=getattr(recommender, "model", None),
                    latency_ms=lat,
                    input_tokens=0,
                    output_tokens=0,
                    estimated_cost_usd=0.0,
                    error=err,
                )
            )
        else:
            successful += 1
            total_latency += float(ai_out.latency_ms or 0.0)
            ai_results.append(ai_out.model_dump())
            db.add(
                RecommendationRecord(
                    finding_id=ai_out.finding_id,
                    scan_id=row.scan_id,
                    rec_type="ai",
                    strategy=ai_out.strategy_used,
                    model=ai_out.model,
                    yaml_fix=ai_out.yaml_fix,
                    root_cause=ai_out.root_cause,
                    impact_if_unfixed=ai_out.impact_if_unfixed,
                    cis_references=ai_out.cis_references,
                    urgency=ai_out.urgency,
                    confidence=ai_out.confidence,
                    latency_ms=ai_out.latency_ms,
                    input_tokens=ai_out.input_tokens,
                    output_tokens=ai_out.output_tokens,
                    estimated_cost_usd=ai_out.estimated_cost_usd,
                    error=None,
                    generated_at=ai_out.generated_at,
                )
            )

    try:
        await db.commit()
    except Exception as e:
        logger.warning("Failed to commit batch RecommendationRecords: %s", e)

    return BatchAnalyzeResponse(
        results=ai_results,
        successful=successful,
        failed=failed,
        total_latency_ms=round(total_latency, 2),
    )
