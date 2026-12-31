"""
Recommendations routes.

GET /api/v1/findings/{id}/recommendation         — Rule-based (persists RecommendationRecord)
GET /api/v1/findings/{id}/ai-recommendation      — AI (Gemini), cached by (scan_id, finding_id, strategy), persists RecommendationRecord
GET /api/v1/findings/{id}/compare-recommendations — Rule + AI Basic + AI Context-Enriched (AI uses the same cache)

Mỗi khuyến nghị kèm `diff`: khác biệt giữa bản vá và cấu hình đang chạy (app/recommender/patch_diff.py).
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
from app.metrics import AI_CACHE_HITS
from app.models.finding import FindingRecord
from app.models.recommendation import (
    AIRecommendation,
    RecommendationRecord,
    RuleRecommendation,
)
from app.recommender.patch_diff import build_patch_diff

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
        "diff": build_patch_diff(unified, recommendation.yaml_fix),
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
    refresh: bool = Query(False, description="Skip the cache and call Gemini again"),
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
    result, error, record = await _ai_recommendation(finding_record, strategy, cache, ai_rec, refresh=refresh)
    if record is not None:
        await _persist_record(db, record)
    if result is None:
        raise HTTPException(
            status_code=502,
            detail=f"AI recommendation generation failed: {error[:200]}",
        )
    return result


@router.get("/findings/{finding_db_id}/compare-recommendations")
async def compare_recommendations(
    finding_db_id: int,
    db: DBSession,
    cache: CacheClient,
    ai_rec: AIRec,
    rule_rec: RuleRec,
    refresh: bool = Query(False, description="Skip the cache and call Gemini again"),
) -> dict:
    """
    So sánh tất cả 3 recommendation approaches cho 1 finding.

    Hai chiến lược AI dùng chung bản lưu tạm với `/ai-recommendation`, nên mở tab so sánh
    không gọi lại Gemini và cho cùng kết quả với tab bên cạnh. Mỗi lần gọi mới, kể cả
    lỗi, được ghi vào `RecommendationRecord`.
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

    # 2. AI: gọi Gemini song song, ghi DB lần lượt vì hai chiến lược dùng chung một session
    ai_results = await asyncio.gather(
        *(
            _ai_recommendation(finding_record, name, cache, ai_rec, refresh=refresh)
            for name in ("basic", "context_enriched")
        )
    )
    for _result, _error, record in ai_results:
        if record is not None:
            await _persist_record(db, record)
    (basic, basic_error, _), (enriched, enriched_error, _) = ai_results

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
                    "diff": build_patch_diff(unified, rule_result.yaml_fix),
                    "reference": rule_result.reference,
                    "latency_ms": rule_latency,
                }
                if rule_result
                else {"available": False, "reason": "No matching rule"}
            ),
            "ai_basic": _compare_entry(basic, basic_error),
            "ai_context_enriched": _compare_entry(enriched, enriched_error),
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


async def _ai_recommendation(
    finding_record: FindingRecord,
    strategy: Literal["basic", "context_enriched"],
    cache,
    ai_rec,
    *,
    refresh: bool = False,
) -> tuple[dict | None, str, RecommendationRecord | None]:
    """
    Lấy khuyến nghị AI từ bản lưu tạm (khóa scan_id, finding_id, strategy) hoặc từ Gemini.

    Trả `(kết quả, lỗi, bản ghi cần lưu)`. Hàm không chạm DB để gọi song song được;
    bản ghi là None khi lấy từ bản lưu tạm.
    """
    unified = finding_record.to_unified()
    scan_id = finding_record.scan_id

    if not refresh:
        cached = await cache.get_ai_recommendation(unified.finding_id, strategy, scan_id=scan_id)
        if cached:
            AI_CACHE_HITS.labels(operation=strategy).inc()
            return {"cached": True, **cached}, "", None

    t0 = time.perf_counter()
    try:
        rec = await ai_rec.recommend(unified, strategy=strategy)
    except Exception as e:
        logger.error("AI recommendation error: %s", e)
        error = str(e)[:1000]
        return None, error, RecommendationRecord(
            finding_id=unified.finding_id,
            scan_id=scan_id,
            rec_type="ai",
            strategy=strategy,
            model=ai_rec.model,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            input_tokens=0,
            output_tokens=0,
            estimated_cost_usd=0.0,
            error=error,
        )

    result = {
        "finding_id": rec.finding_id,
        "type": "ai_generated",
        "strategy": rec.strategy_used,
        "model": rec.model,
        "root_cause": rec.root_cause,
        "yaml_fix": rec.yaml_fix,
        "diff": build_patch_diff(unified, rec.yaml_fix),
        "impact_if_unfixed": rec.impact_if_unfixed,
        "cis_references": rec.cis_references,
        "urgency": rec.urgency,
        "confidence": rec.confidence,
        "latency_ms": rec.latency_ms,
        "input_tokens": rec.input_tokens,
        "output_tokens": rec.output_tokens,
        "estimated_cost_usd": rec.estimated_cost_usd,
        "generated_at": rec.generated_at.isoformat(),
    }
    await cache.set_ai_recommendation(unified.finding_id, strategy, result, scan_id=scan_id)
    return {"cached": False, **result}, "", _record_from_ai(rec, scan_id=scan_id)


def _compare_entry(result: dict | None, error: str) -> dict:
    if result is None:
        return {"available": False, "error": error}
    return {"available": True, **result, "strategy_used": result["strategy"]}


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
