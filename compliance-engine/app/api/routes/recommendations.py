"""
Recommendations routes.

GET /api/v1/findings/{id}/recommendation         — Rule-based (persists RecommendationRecord)
GET /api/v1/findings/{id}/ai-recommendation      — AI (Gemini), cached by (scan_id, finding_id, strategy), persists RecommendationRecord
GET /api/v1/findings/{id}/compare-recommendations — Rule + AI Basic + AI Context-Enriched
GET /api/v1/recommendations/records              — JSON list + latency/token/cost summary
GET /api/v1/recommendations/export.csv           — CSV export for thesis experiments
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import math
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, desc, select

from app.api.dependencies import AIRec, CacheClient, DBSession, RuleRec
from app.models.finding import FindingRecord
from app.models.recommendation import (
    AIRecommendation,
    RecommendationRecord,
    RuleRecommendation,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["recommendations"])

_CSV_FIELDS: tuple[str, ...] = (
    "id",
    "scan_id",
    "finding_id",
    "rec_type",
    "rule_id",
    "strategy",
    "model",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "estimated_cost_usd",
    "urgency",
    "confidence",
    "error",
    "generated_at",
)


@router.get("/findings/{finding_db_id}/recommendation")
async def get_rule_recommendation(
    finding_db_id: int,
    db: DBSession,
    rule_rec: RuleRec,
) -> dict:
    """
    Get rule-based recommendation cho finding và lưu vào `recommendations`.

    Deterministic, <1ms latency.
    Trả về 404 nếu finding không có rule phù hợp (vẫn ghi record miss cho thống kê coverage).
    """
    finding_record = await _get_finding_record(finding_db_id, db)
    unified = finding_record.to_unified()

    t0 = time.perf_counter()
    recommendation = rule_rec.get_recommendation(unified)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    if not recommendation:
        await _persist_record(
            db,
            RecommendationRecord(
                finding_id=unified.finding_id,
                scan_id=finding_record.scan_id,
                rec_type="rule",
                latency_ms=latency_ms,
                input_tokens=0,
                output_tokens=0,
                estimated_cost_usd=0.0,
                error="no_matching_rule",
            ),
        )
        raise HTTPException(
            status_code=404,
            detail=(
                f"No rule-based recommendation available for finding '{unified.finding_id}'. "
                f"Use /ai-recommendation for unseen violations."
            ),
        )

    await _persist_record(
        db,
        _record_from_rule(recommendation, scan_id=finding_record.scan_id, latency_ms=latency_ms),
    )

    return {
        "finding_id": recommendation.finding_id,
        "type": "rule_based",
        "rule_id": recommendation.rule_id,
        "title": recommendation.title,
        "fix_description": recommendation.fix_description,
        "yaml_fix": recommendation.yaml_fix,
        "reference": recommendation.reference,
        "generated_at": recommendation.generated_at.isoformat(),
        "latency_ms": latency_ms,
    }


@router.get("/findings/{finding_db_id}/ai-recommendation")
async def get_ai_recommendation(
    finding_db_id: int,
    db: DBSession,
    cache: CacheClient,
    ai_rec: AIRec,
    strategy: Literal["basic", "context_enriched"] = Query(
        "context_enriched",
        description="Prompt strategy for AI recommendation comparison",
    ),
) -> dict:
    """
    Get AI recommendation từ Gemini API.

    Cached trong Redis 30 phút theo `(scan_id, finding_id, strategy)` để không trả
    kết quả cũ khi finding thay đổi ở scan mới. Ghi `RecommendationRecord` cho
    mỗi lần gọi mới (kể cả khi lỗi).
    """
    if ai_rec is None:
        raise HTTPException(
            status_code=503,
            detail="AI recommender not available. Set GEMINI_API_KEY environment variable.",
        )

    finding_record = await _get_finding_record(finding_db_id, db)
    unified = finding_record.to_unified()
    scan_id = finding_record.scan_id

    # Try cache keyed by scan_id + finding_id + strategy
    cached = await cache.get_ai_recommendation(unified.finding_id, strategy, scan_id=scan_id)
    if cached:
        logger.debug(
            "AI recommendation cache hit: scan=%s finding=%s strategy=%s",
            scan_id,
            unified.finding_id,
            strategy,
        )
        return {"cached": True, **cached}

    # Generate new recommendation
    t0 = time.perf_counter()
    try:
        recommendation = await ai_rec.recommend(unified, strategy=strategy)
    except Exception as e:
        err_latency = round((time.perf_counter() - t0) * 1000.0, 2)
        await _persist_record(
            db,
            RecommendationRecord(
                finding_id=unified.finding_id,
                scan_id=scan_id,
                rec_type="ai",
                strategy=strategy,
                model=ai_rec.model,
                latency_ms=err_latency,
                input_tokens=0,
                output_tokens=0,
                estimated_cost_usd=0.0,
                error=str(e)[:1000],
            ),
        )
        logger.error("AI recommendation error: %s", e)
        raise HTTPException(
            status_code=502,
            detail=f"AI recommendation generation failed: {str(e)[:200]}",
        )

    await _persist_record(db, _record_from_ai(recommendation, scan_id=scan_id))

    result = {
        "finding_id": recommendation.finding_id,
        "type": "ai_generated",
        "strategy": recommendation.strategy_used,
        "model": recommendation.model,
        "root_cause": recommendation.root_cause,
        "yaml_fix": recommendation.yaml_fix,
        "impact_if_unfixed": recommendation.impact_if_unfixed,
        "cis_references": recommendation.cis_references,
        "urgency": recommendation.urgency,
        "confidence": recommendation.confidence,
        "latency_ms": recommendation.latency_ms,
        "input_tokens": recommendation.input_tokens,
        "output_tokens": recommendation.output_tokens,
        "estimated_cost_usd": recommendation.estimated_cost_usd,
        "generated_at": recommendation.generated_at.isoformat(),
    }

    await cache.set_ai_recommendation(unified.finding_id, strategy, result, scan_id=scan_id)

    return {"cached": False, **result}


@router.get("/findings/{finding_db_id}/compare-recommendations")
async def compare_recommendations(
    finding_db_id: int,
    db: DBSession,
    cache: CacheClient,
    ai_rec: AIRec,
    rule_rec: RuleRec,
) -> dict:
    """
    So sánh tất cả 3 recommendation approaches cho 1 finding và ghi đầy đủ
    `RecommendationRecord` (rule + ai basic + ai context_enriched, kể cả lỗi).
    """
    if ai_rec is None:
        raise HTTPException(status_code=503, detail="AI recommender not available")

    finding_record = await _get_finding_record(finding_db_id, db)
    unified = finding_record.to_unified()
    scan_id = finding_record.scan_id

    # 1. Rule-based
    t_rule = time.perf_counter()
    rule_result = rule_rec.get_recommendation(unified)
    rule_latency = round((time.perf_counter() - t_rule) * 1000.0, 3)
    if rule_result:
        await _persist_record(db, _record_from_rule(rule_result, scan_id=scan_id, latency_ms=rule_latency))
    else:
        await _persist_record(
            db,
            RecommendationRecord(
                finding_id=unified.finding_id,
                scan_id=scan_id,
                rec_type="rule",
                latency_ms=rule_latency,
                input_tokens=0,
                output_tokens=0,
                estimated_cost_usd=0.0,
                error="no_matching_rule",
            ),
        )

    # 2. AI both strategies (parallel, capturing errors individually)
    async def _run_strategy(strategy_name: Literal["basic", "context_enriched"]):
        t_ai = time.perf_counter()
        try:
            rec = await ai_rec.recommend(unified, strategy=strategy_name)
            return rec, None, rec.latency_ms
        except Exception as exc:
            return None, str(exc)[:1000], round((time.perf_counter() - t_ai) * 1000.0, 2)

    (basic_rec, basic_err, basic_lat), (enr_rec, enr_err, enr_lat) = await asyncio.gather(
        _run_strategy("basic"),
        _run_strategy("context_enriched"),
    )

    both_ai: dict[str, AIRecommendation] = {}
    for strategy_name, rec, err, lat in (
        ("basic", basic_rec, basic_err, basic_lat),
        ("context_enriched", enr_rec, enr_err, enr_lat),
    ):
        if rec is not None:
            both_ai[strategy_name] = rec
            await _persist_record(db, _record_from_ai(rec, scan_id=scan_id))
        else:
            await _persist_record(
                db,
                RecommendationRecord(
                    finding_id=unified.finding_id,
                    scan_id=scan_id,
                    rec_type="ai",
                    strategy=strategy_name,
                    model=ai_rec.model,
                    latency_ms=lat,
                    input_tokens=0,
                    output_tokens=0,
                    estimated_cost_usd=0.0,
                    error=err,
                ),
            )

    return {
        "finding_id": unified.finding_id,
        "finding_title": unified.title,
        "finding_severity": unified.severity.value,
        "recommendations": {
            "rule_based": (
                {
                    "available": True,
                    "rule_id": rule_result.rule_id,
                    "title": rule_result.title,
                    "fix_description": rule_result.fix_description,
                    "yaml_fix": rule_result.yaml_fix,
                    "reference": rule_result.reference,
                    "latency_ms": rule_latency,
                }
                if rule_result
                else {"available": False, "reason": "No matching rule"}
            ),
            "ai_basic": (
                {
                    "available": True,
                    **both_ai["basic"].model_dump(),
                }
                if "basic" in both_ai
                else {"available": False, "error": basic_err}
            ),
            "ai_context_enriched": (
                {
                    "available": True,
                    **both_ai["context_enriched"].model_dump(),
                }
                if "context_enriched" in both_ai
                else {"available": False, "error": enr_err}
            ),
        },
    }


@router.get("/recommendations/records")
async def list_recommendation_records(
    db: DBSession,
    scan_id: int | None = Query(None, description="Filter by scan_id"),
    rec_type: Literal["rule", "ai"] | None = Query(None, description="Filter by rec_type: rule|ai"),
    strategy: Literal["basic", "context_enriched"] | None = Query(None, description="Filter by AI strategy"),
    limit: int = Query(500, ge=1, le=5000),
) -> dict:
    """
    Trả danh sách `RecommendationRecord` và bảng thống kê latency/token/chi phí
    (avg, p95, $/1,000 calls) phục vụ theo dõi thực nghiệm.
    """
    records = await _query_recommendation_records(
        db, scan_id=scan_id, rec_type=rec_type, strategy=strategy, limit=limit
    )
    return {
        "total": len(records),
        "summary": _summarize_records(records),
        "records": [_serialize_record(r) for r in records],
    }


@router.get("/recommendations/export.csv")
async def export_recommendations_csv(
    db: DBSession,
    scan_id: int | None = Query(None, description="Filter by scan_id"),
    rec_type: Literal["rule", "ai"] | None = Query(None, description="Filter by rec_type: rule|ai"),
    strategy: Literal["basic", "context_enriched"] | None = Query(None, description="Filter by AI strategy"),
    limit: int = Query(5000, ge=1, le=20000),
) -> StreamingResponse:
    """Xuất bảng `recommendations` ra CSV (latency, model, token vào/ra, chi phí, scan_id, lỗi)."""
    records = await _query_recommendation_records(
        db, scan_id=scan_id, rec_type=rec_type, strategy=strategy, limit=limit
    )

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(_CSV_FIELDS))
    writer.writeheader()
    for r in records:
        writer.writerow(_serialize_record(r))

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="recommendations.csv"'},
    )


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def _record_from_rule(
    rec: RuleRecommendation,
    *,
    scan_id: int | None,
    latency_ms: float,
) -> RecommendationRecord:
    return RecommendationRecord(
        finding_id=rec.finding_id,
        scan_id=scan_id,
        rec_type="rule",
        rule_id=rec.rule_id,
        title=rec.title,
        fix_description=rec.fix_description,
        yaml_fix=rec.yaml_fix,
        reference=rec.reference,
        latency_ms=latency_ms,
        input_tokens=0,
        output_tokens=0,
        estimated_cost_usd=0.0,
        error=None,
        generated_at=rec.generated_at,
    )


def _record_from_ai(
    rec: AIRecommendation,
    *,
    scan_id: int | None,
) -> RecommendationRecord:
    return RecommendationRecord(
        finding_id=rec.finding_id,
        scan_id=scan_id,
        rec_type="ai",
        strategy=rec.strategy_used,
        model=rec.model,
        yaml_fix=rec.yaml_fix,
        root_cause=rec.root_cause,
        impact_if_unfixed=rec.impact_if_unfixed,
        cis_references=rec.cis_references,
        urgency=rec.urgency,
        confidence=rec.confidence,
        latency_ms=rec.latency_ms,
        input_tokens=rec.input_tokens,
        output_tokens=rec.output_tokens,
        estimated_cost_usd=rec.estimated_cost_usd,
        error=None,
        generated_at=rec.generated_at,
    )


async def _persist_record(db, record: RecommendationRecord) -> None:
    try:
        db.add(record)
        await db.commit()
    except Exception as e:
        logger.warning("Failed to persist RecommendationRecord for %s: %s", record.finding_id, e)
        try:
            await db.rollback()
        except Exception:
            pass


async def _query_recommendation_records(
    db,
    *,
    scan_id: int | None,
    rec_type: str | None,
    strategy: str | None,
    limit: int,
) -> list[RecommendationRecord]:
    conditions = []
    if scan_id is not None:
        conditions.append(RecommendationRecord.scan_id == scan_id)
    if rec_type:
        conditions.append(RecommendationRecord.rec_type == rec_type)
    if strategy:
        conditions.append(RecommendationRecord.strategy == strategy)

    stmt = select(RecommendationRecord).order_by(desc(RecommendationRecord.id)).limit(limit)
    if conditions:
        stmt = stmt.where(and_(*conditions))
    result = await db.execute(stmt)
    return list(result.scalars().all())


def _serialize_record(r: RecommendationRecord) -> dict:
    return {
        "id": r.id,
        "scan_id": r.scan_id,
        "finding_id": r.finding_id,
        "rec_type": r.rec_type,
        "rule_id": r.rule_id,
        "strategy": r.strategy,
        "model": r.model,
        "latency_ms": r.latency_ms,
        "input_tokens": r.input_tokens or 0,
        "output_tokens": r.output_tokens or 0,
        "estimated_cost_usd": r.estimated_cost_usd or 0.0,
        "urgency": r.urgency,
        "confidence": r.confidence,
        "error": r.error or "",
        "generated_at": r.generated_at.isoformat() if r.generated_at else "",
    }


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((p / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def _summarize_records(records: list[RecommendationRecord]) -> dict:
    groups: dict[str, list[RecommendationRecord]] = {}
    for r in records:
        key = r.rec_type if r.rec_type == "rule" else f"ai:{r.strategy or 'unknown'}"
        groups.setdefault(key, []).append(r)

    summary: dict[str, dict] = {}
    for key, items in sorted(groups.items()):
        ok_items = [x for x in items if not x.error]
        latencies = [float(x.latency_ms) for x in ok_items if x.latency_ms is not None]
        total_in = sum(int(x.input_tokens or 0) for x in ok_items)
        total_out = sum(int(x.output_tokens or 0) for x in ok_items)
        total_cost = sum(float(x.estimated_cost_usd or 0.0) for x in ok_items)
        n_ok = len(ok_items)
        summary[key] = {
            "total": len(items),
            "succeeded": n_ok,
            "errors": len(items) - n_ok,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            "p95_latency_ms": _percentile(latencies, 95),
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_cost_usd": round(total_cost, 6),
            "cost_per_1000_calls_usd": round((total_cost / n_ok) * 1000.0, 4) if n_ok else 0.0,
        }
    return summary


async def _get_finding_record(finding_db_id: int, db) -> FindingRecord:
    """Lấy FindingRecord từ DB, raise 404 nếu không tìm thấy."""
    result = await db.execute(
        select(FindingRecord).where(FindingRecord.id == finding_db_id)
    )
    finding = result.scalar_one_or_none()
    if not finding:
        raise HTTPException(status_code=404, detail=f"Finding {finding_db_id} not found")
    return finding
