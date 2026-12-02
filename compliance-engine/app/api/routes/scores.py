"""
Scores routes — trả về compliance scores với Redis caching.

  GET /scores                    điểm cluster-wide mới nhất (scope=cluster)
  GET /scores/history            lịch sử cluster | namespace | 1 workload
  GET /scores/workloads          điểm từng workload của một scan (audit 5.3)
  GET /scores/infrastructure     điểm hạ tầng: kube-bench + ClusterPolicyReport
  GET /scores/{namespace}        điểm namespace mới nhất (scope=namespace)

Mỗi score có `scope`, `coverage`, `valid`, `sources` và domain `status`
(audit 5.2): domain thiếu dữ liệu có score null, không phải 100.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import and_, func, or_, select

from app.api.dependencies import CacheClient, DBSession
from app.models.score import ScoreRecord, ScoreScope

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/scores", tags=["scores"])

# Bản ghi trước khi có cột scope (scope NULL): namespace NULL = cluster, ngược lại namespace.
_CLUSTER = or_(
    ScoreRecord.scope == ScoreScope.CLUSTER.value,
    and_(ScoreRecord.scope.is_(None), ScoreRecord.namespace.is_(None)),
)


def _namespace_scope(namespace: str):
    return and_(
        ScoreRecord.namespace == namespace,
        or_(ScoreRecord.scope == ScoreScope.NAMESPACE.value, ScoreRecord.scope.is_(None)),
    )


async def _latest(db, condition) -> Optional[ScoreRecord]:
    result = await db.execute(
        select(ScoreRecord)
        .where(condition)
        .order_by(ScoreRecord.scanned_at.desc(), ScoreRecord.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


@router.get("", response_model=dict)
async def get_latest_scores(
    db: DBSession,
    cache: CacheClient,
) -> dict:
    """
    Điểm cluster-wide mới nhất. Không bao giờ trả điểm của scan một namespace
    hay điểm workload (audit 5.3). Response được cache trong Redis 5 phút.
    """
    cached = await cache.get_scores("all")
    if cached:
        logger.debug("Scores cache hit: namespace=all")
        return {"cached": True, **cached.model_dump(mode="json")}

    score_record = await _latest(db, _CLUSTER)
    if not score_record:
        raise HTTPException(status_code=404, detail="No cluster-wide scores available. Run a scan with body {}.")

    score_result = score_record.to_score_result()
    await cache.set_scores(score_result, "all")
    return {"cached": False, **score_result.model_dump(mode="json")}


@router.get("/history")
async def get_scores_history(
    db: DBSession,
    limit: int = Query(10, ge=1, le=50, description="Number of historical scores"),
    namespace: Optional[str] = Query(None, description="Lịch sử của namespace (scope=namespace)"),
    workload: Optional[str] = Query(None, description="Tên workload (cần namespace) → scope=workload"),
) -> dict:
    """
    Lịch sử điểm để vẽ trend. Mặc định cluster-wide; có `namespace` → điểm
    namespace; có `namespace` + `workload` → điểm của workload đó qua các scan.
    """
    if workload and not namespace:
        raise HTTPException(status_code=422, detail="workload requires namespace")
    if workload:
        cond = and_(
            ScoreRecord.scope == ScoreScope.WORKLOAD.value,
            ScoreRecord.namespace == namespace,
            ScoreRecord.workload_name == workload,
        )
    elif namespace:
        cond = _namespace_scope(namespace)
    else:
        cond = _CLUSTER

    result = await db.execute(
        select(ScoreRecord).where(cond).order_by(ScoreRecord.scanned_at.desc(), ScoreRecord.id.desc()).limit(limit)
    )
    records = result.scalars().all()

    history = [
        {
            "scan_id": r.scan_id,
            "overall_score": r.overall_score,
            "classification": r.classification,
            "scanned_at": r.scanned_at.isoformat(),
            "total_findings": r.total_findings or 0,
            "total_failed": r.total_failed or 0,
            "coverage": r.coverage,
            "valid": r.valid,
        }
        for r in reversed(records)  # Chronological order for chart
    ]

    return {"history": history, "count": len(history)}


@router.get("/workloads")
async def get_workload_scores(
    db: DBSession,
    namespace: str = Query(..., description="Namespace, ví dụ compliance-test"),
    scan_id: Optional[int] = Query(None, description="Scan cụ thể; mặc định scan mới nhất có điểm workload"),
) -> dict:
    """Điểm riêng của từng workload trong namespace, từ cùng một scan (audit 5.3)."""
    base = and_(ScoreRecord.scope == ScoreScope.WORKLOAD.value, ScoreRecord.namespace == namespace)
    if scan_id is None:
        scan_id = (await db.execute(select(func.max(ScoreRecord.scan_id)).where(base))).scalar_one_or_none()
        if scan_id is None:
            raise HTTPException(status_code=404, detail=f"No workload scores for namespace '{namespace}'.")

    result = await db.execute(
        select(ScoreRecord).where(base, ScoreRecord.scan_id == scan_id).order_by(ScoreRecord.workload_name)
    )
    records = result.scalars().all()
    if not records:
        raise HTTPException(status_code=404, detail=f"No workload scores for namespace '{namespace}' in scan {scan_id}.")

    workloads = [r.to_score_result().model_dump(mode="json") for r in records]
    return {
        "scan_id": scan_id,
        "namespace": namespace,
        "scanned_at": records[0].scanned_at.isoformat(),
        "count": len(workloads),
        "workloads": workloads,
    }


@router.get("/infrastructure")
async def get_infrastructure_scores(db: DBSession) -> dict:
    """Điểm hạ tầng mới nhất: kube-bench + ClusterPolicyReport, tách khỏi điểm workload."""
    record = await _latest(db, ScoreRecord.scope == ScoreScope.INFRASTRUCTURE.value)
    if not record:
        raise HTTPException(status_code=404, detail="No infrastructure scores available. Run a scan first.")
    return record.to_score_result().model_dump(mode="json")


@router.get("/{namespace}")
async def get_namespace_scores(
    namespace: str,
    db: DBSession,
    cache: CacheClient,
) -> dict:
    """Điểm mới nhất của một namespace (scan có `{"namespace": ...}`)."""
    cached = await cache.get_scores(namespace)
    if cached:
        return {"cached": True, **cached.model_dump(mode="json")}

    score_record = await _latest(db, _namespace_scope(namespace))
    if not score_record:
        raise HTTPException(
            status_code=404,
            detail=f"No scores for namespace '{namespace}'. Run a scan with namespace filter.",
        )

    score_result = score_record.to_score_result()
    await cache.set_scores(score_result, namespace)
    return {"cached": False, **score_result.model_dump(mode="json")}
