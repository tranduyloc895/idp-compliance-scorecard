"""`/compare-recommendations` dùng chung cache với `/ai-recommendation` và luôn kèm diff."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_ai_recommender, get_cache, get_db, get_rule_recommender
from app.api.routes.recommendations import router
from app.models.finding import FindingRecord
from app.models.recommendation import AIRecommendation
from app.recommender.rules import RuleBasedRecommender

SPEC = {
    "labels": {"app": "web"},
    "selector": {"app": "web"},
    "podLabels": {"app": "web"},
    "containers": [{"name": "app", "image": "nginx:1.27", "ports": [8080]}],
}
PATCH = """
apiVersion: apps/v1
kind: Deployment
metadata: {name: web, namespace: shop}
spec: {template: {spec: {containers: [{name: app, securityContext: {capabilities: {drop: [ALL]}}}]}}}
"""


class MemoryCache:
    def __init__(self) -> None:
        self.data: dict = {}

    async def get_ai_recommendation(self, finding_id, strategy, scan_id=None):
        return self.data.get((scan_id, finding_id, strategy))

    async def set_ai_recommendation(self, finding_id, strategy, rec, scan_id=None):
        self.data[(scan_id, finding_id, strategy)] = rec


@pytest.fixture
def api():
    record = FindingRecord(
        id=1, scan_id=5, finding_id="KYV-drop-all-capabilities-0123abcd", source="kyverno",
        category="workload_security", severity="high", status="fail", finding_type="check",
        resource_kind="Deployment", resource_name="web", resource_namespace="shop",
        workload_kind="Deployment", workload_name="web", title="Policy violation: drop-all-capabilities",
        description="", raw_metadata={"policy": "drop-all-capabilities", "workload_spec": SPEC},
        collected_at=datetime(2026, 12, 31),
    )
    db = MagicMock()
    db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=record)))
    db.commit, db.rollback = AsyncMock(), AsyncMock()

    async def recommend(finding, strategy):
        return AIRecommendation(
            finding_id=finding.finding_id, strategy_used=strategy, model="m", root_cause="r", yaml_fix=PATCH,
            impact_if_unfixed="i", cis_references=[], urgency="soon", confidence=0.9, latency_ms=10.0,
        )

    ai = MagicMock(model="m", recommend=AsyncMock(side_effect=recommend))
    app = FastAPI()
    app.include_router(router)
    cache = MemoryCache()
    app.dependency_overrides = {
        get_db: lambda: db, get_cache: lambda: cache, get_ai_recommender: lambda: ai,
        get_rule_recommender: RuleBasedRecommender,
    }
    return TestClient(app), ai


def test_compare_reuses_the_single_recommendation(api):
    client, ai = api
    single = client.get("/findings/1/ai-recommendation?strategy=basic").json()
    assert single["cached"] is False and ai.recommend.await_count == 1

    recs = client.get("/findings/1/compare-recommendations").json()["recommendations"]
    assert ai.recommend.await_count == 2  # chỉ gọi thêm context_enriched
    assert recs["ai_basic"]["cached"] is True and recs["ai_basic"]["strategy_used"] == "basic"
    assert recs["ai_context_enriched"]["cached"] is False
    for name in ("rule_based", "ai_basic", "ai_context_enriched"):
        assert recs[name]["diff"]["status"] == "changed", name
        assert "+" in recs[name]["diff"]["text"]

    client.get("/findings/1/compare-recommendations")
    assert ai.recommend.await_count == 2


def test_refresh_calls_gemini_again(api):
    client, ai = api
    client.get("/findings/1/compare-recommendations")
    client.get("/findings/1/compare-recommendations?refresh=true")
    assert ai.recommend.await_count == 4


def test_one_failing_strategy_does_not_hide_the_others(api):
    client, ai = api
    ok = ai.recommend.side_effect

    async def flaky(finding, strategy):
        if strategy == "basic":
            raise RuntimeError("quota")
        return await ok(finding, strategy)

    ai.recommend.side_effect = flaky
    recs = client.get("/findings/1/compare-recommendations").json()["recommendations"]
    assert recs["ai_basic"] == {"available": False, "error": "quota"}
    assert recs["ai_context_enriched"]["available"] and recs["rule_based"]["available"]
