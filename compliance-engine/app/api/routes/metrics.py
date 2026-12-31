"""GET /metrics cho Prometheus. Nằm ngoài /api/v1 nên proxy của Backstage không đi tới được."""

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

import app.metrics  # noqa: F401  — đăng ký số liệu ngay cả khi chưa có lần quét nào

router = APIRouter(tags=["metrics"])


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
