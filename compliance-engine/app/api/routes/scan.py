"""
Scan routes — POST /api/v1/scan, GET /api/v1/scan/{id}, GET /api/v1/scans

Trigger compliance scan và theo dõi trạng thái.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Body, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func

from app.api.dependencies import CacheClient, DBSession
from app.metrics import record_scan, record_scan_failure
from app.models.finding import FindingRecord
from app.models.scan import ScanRecord, ScanStatus
from app.models.score import ScoreRecord

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/scans", tags=["scan"])


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------


class ScanRequest(BaseModel):
    namespace: Optional[str] = None  # None = cluster-wide scan


class ScanResponse(BaseModel):
    scan_id: int
    status: str
    namespace_filter: Optional[str]
    started_at: datetime
    message: str


class ScanDetailResponse(BaseModel):
    scan_id: int
    status: str
    namespace_filter: Optional[str]
    started_at: datetime
    completed_at: Optional[datetime]
    total_findings: int
    error_message: Optional[str]
    # Audit 5.2: scan hợp lệ khi mọi nguồn bắt buộc có dữ liệu. None khi chưa xong.
    valid: Optional[bool] = None
    # {source: {status: ok|empty|error, reports, findings, error}}
    sources: dict[str, dict] = {}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("", response_model=ScanResponse, status_code=202)
async def trigger_scan(
    background_tasks: BackgroundTasks,
    db: DBSession,
    cache: CacheClient,
    request: Optional[ScanRequest] = Body(default=None),
) -> ScanResponse:
    """
    Trigger a new compliance scan.

    Scan chạy background — response trả về ngay với scan_id.
    Poll GET /api/v1/scans/{scan_id} để theo dõi progress.

    Client nên gửi `Content-Type: application/json` và body `{}` (cluster-wide)
    hoặc `{"namespace": "compliance-test"}`. Body rỗng được coi như `{}` (audit #15).
    """
    if request is None:
        request = ScanRequest()
    # Tạo ScanRecord với status PENDING
    scan = ScanRecord(
        status=ScanStatus.PENDING,
        started_at=datetime.utcnow(),
        namespace_filter=request.namespace,
    )
    db.add(scan)
    await db.flush()  # Get scan.id
    await db.commit()

    # Run scan in background
    background_tasks.add_task(_run_scan_background, scan.id, request.namespace, cache)

    return ScanResponse(
        scan_id=scan.id,
        status=ScanStatus.PENDING,
        namespace_filter=request.namespace,
        started_at=scan.started_at,
        message=f"Scan {scan.id} queued. Poll GET /api/v1/scans/{scan.id} for status.",
    )


@router.get("/{scan_id}", response_model=ScanDetailResponse)
async def get_scan(scan_id: int, db: DBSession) -> ScanDetailResponse:
    """Get scan details và status."""
    result = await db.execute(select(ScanRecord).where(ScanRecord.id == scan_id))
    scan = result.scalar_one_or_none()

    if not scan:
        raise HTTPException(status_code=404, detail=f"Scan {scan_id} not found")

    return ScanDetailResponse(
        scan_id=scan.id,
        status=scan.status,
        namespace_filter=scan.namespace_filter,
        started_at=scan.started_at,
        completed_at=scan.completed_at,
        total_findings=scan.total_findings or 0,
        error_message=scan.error_message,
        valid=scan.valid,
        sources=scan.source_status or {},
    )


@router.get("", tags=["scan"])
async def list_scans(
    db: DBSession,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    """List all scans (paginated), newest first."""
    result = await db.execute(
        select(ScanRecord)
        .order_by(ScanRecord.started_at.desc())
        .limit(limit)
        .offset(offset)
    )
    scans = result.scalars().all()

    count_result = await db.execute(select(func.count(ScanRecord.id)))
    total = count_result.scalar_one()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "scans": [
            {
                "scan_id": s.id,
                "status": s.status,
                "namespace_filter": s.namespace_filter,
                "started_at": s.started_at.isoformat(),
                "completed_at": s.completed_at.isoformat() if s.completed_at else None,
                "total_findings": s.total_findings or 0,
                "valid": s.valid,
            }
            for s in scans
        ],
    }


# ---------------------------------------------------------------------------
# Background scan task
# ---------------------------------------------------------------------------


async def _run_scan_background(
    scan_id: int,
    namespace: Optional[str],
    cache: CacheClient,
) -> None:
    """
    Background task: Thu thập → normalize → score → persist.

    Import các dependencies ở đây để tránh circular imports.
    """
    from app.database import get_session_factory
    from app.collector.aggregator import ComplianceAggregator
    from app.normalizer.mapper import NormalizerMapper, enrich_workload_metadata, merge_duplicates
    from app.scorer.scopes import build_scores
    from app.models.finding import FindingRecord, FindingType
    from app.models.score import ScoreRecord, ScoreScope

    factory = get_session_factory()
    started = time.perf_counter()

    async with factory() as db:
        try:
            # Update status → RUNNING
            result = await db.execute(select(ScanRecord).where(ScanRecord.id == scan_id))
            scan = result.scalar_one()
            scan.status = ScanStatus.RUNNING
            await db.commit()

            from app.config import settings

            if settings.COLLECTOR_MODE == "fixtures":
                aggregator = ComplianceAggregator(None, fixtures_dir=settings.FIXTURES_DIR)
            else:
                # Get K8s client from module-level state
                from app.main import app as _app
                k8s_client = getattr(_app.state, "k8s_client", None)

                if k8s_client is None:
                    raise RuntimeError("K8s client not available — are you running in-cluster?")
                aggregator = ComplianceAggregator(k8s_client)

            # 1. Collect (kèm trạng thái từng nguồn — audit 5.2)
            collected = await aggregator.collect_all(namespace)

            # 2. Normalize + gộp cùng check trên Deployment/ReplicaSet/Pod (audit 5.3)
            #    + bổ sung container_name/image từ Trivy sang Kyverno cùng workload
            mapper = NormalizerMapper()
            unified_findings = enrich_workload_metadata(
                merge_duplicates(mapper.normalize_all(collected.findings)),
                collected.workloads,
            )

            # 3. Score theo phạm vi: cluster|namespace, infrastructure, từng workload
            scan_scores = build_scores(unified_findings, collected.sources, scan_id, namespace)

            # 4. Persist findings
            for uf in unified_findings:
                record = FindingRecord(
                    scan_id=scan_id,
                    finding_id=uf.finding_id,
                    source=uf.source,
                    category=uf.category.value,
                    severity=uf.severity.value,
                    status=uf.status.value,
                    finding_type=uf.finding_type.value,
                    resource_kind=uf.resource.kind,
                    resource_name=uf.resource.name,
                    resource_namespace=uf.resource.namespace,
                    workload_kind=uf.workload_kind,
                    workload_name=uf.workload_name,
                    title=uf.title,
                    description=uf.description,
                    raw_metadata=uf.raw_metadata,
                    collected_at=uf.collected_at,
                )
                db.add(record)

            # 5. Persist scores
            for score_result in scan_scores.scores:
                db.add(ScoreRecord.from_score_result(score_result))

            # 6. Update scan status. COMPLETED = pipeline chạy xong; `valid` cho
            #    biết dữ liệu có đủ để dùng điểm hay không (audit 5.2).
            scan.status = ScanStatus.COMPLETED
            scan.completed_at = datetime.utcnow()
            # Số check (PASS/FAIL); CVE là chi tiết, không đếm (P2)
            scan.total_findings = sum(1 for f in unified_findings if f.finding_type == FindingType.CHECK)
            scan.valid = scan_scores.valid
            scan.source_status = {k: v.summary() for k, v in collected.sources.items()}
            if not scan_scores.valid:
                bad = {k: v.status.value for k, v in collected.sources.items() if v.status.value != "ok"}
                scan.error_message = f"Incomplete data — sources not ok: {bad}"[:1000]
            await db.commit()

            # 7. Invalidate cache
            await cache.invalidate_all_scan_results()

            # 8. Số liệu Prometheus. Lỗi ở đây không được biến lần quét đã lưu thành FAILED.
            try:
                record_scan(
                    valid=scan_scores.valid,
                    duration_s=time.perf_counter() - started,
                    finished_at=time.time(),
                    scores=scan_scores.scores,
                    sources=collected.sources,
                )
            except Exception:  # noqa: BLE001
                logger.exception("Scan %d: cannot record metrics", scan_id)

            primary = scan_scores.scores[0]
            logger.info(
                "Scan %d completed: %d findings, %s score=%s (%s), valid=%s, %d workload scores",
                scan_id,
                len(unified_findings),
                primary.scope.value,
                primary.overall_score,
                primary.classification.value if primary.classification else "-",
                scan_scores.valid,
                sum(1 for r in scan_scores.scores if r.scope == ScoreScope.WORKLOAD),
            )

        except Exception as e:
            logger.error("Scan %d failed: %s", scan_id, e, exc_info=True)
            record_scan_failure(time.perf_counter() - started)
            try:
                scan.status = ScanStatus.FAILED
                scan.error_message = str(e)[:1000]
                scan.completed_at = datetime.utcnow()
                await db.commit()
            except Exception:
                pass
