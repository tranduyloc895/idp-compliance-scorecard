"""
Tests cho Chặng 2 (feat/ai-recommender):
  - Token & cost accounting (gồm thinking tokens)
  - Health check không gọi generate_content (chỉ models.get + TTL cache)
  - Context-enriched prompt có workload metadata thật
  - RecommendationRecord persistence cho rule (hit/miss) và AI (success/error)
  - CSV export & JSON telemetry summary (/api/v1/recommendations/export.csv & /records)
  - Cache theo scan_id cho AI recommendation, AI summary và remediation plan
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_ai_recommender, get_cache, get_db, get_rule_recommender
from app.api.routes.ai_analysis import router as ai_router
from app.api.routes.recommendations import router as rec_router
from app.models.ai_summary import AISummary, PriorityFix, RemediationPhase, RemediationPlan
from app.models.finding import (
    ComplianceCategory,
    FindingRecord,
    FindingStatus,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.models.recommendation import AIRecommendation, RecommendationRecord
from app.models.score import Classification, DomainScore, ScoreResult
from app.recommender.ai_recommender import (
    AIRecommender,
    estimate_cost_usd,
    extract_usage_tokens,
    parse_retry_delay_seconds,
)
from app.recommender.rules import RuleBasedRecommender


def _make_finding_record(
    *,
    db_id: int = 10,
    scan_id: int = 5,
    finding_id: str = "KYV-require-run-as-non-root-0950b346",
    title: str = "Policy violation: require-run-as-non-root",
    description: str = "Container runs as root",
    raw_metadata: dict | None = None,
) -> FindingRecord:
    return FindingRecord(
        id=db_id,
        scan_id=scan_id,
        finding_id=finding_id,
        source="kyverno",
        category="workload_security",
        severity="high",
        status="fail",
        finding_type="check",
        resource_kind="Deployment",
        resource_name="workload-a-poor",
        resource_namespace="compliance-test",
        workload_kind="Deployment",
        workload_name="workload-a-poor",
        title=title,
        description=description,
        raw_metadata=(
            raw_metadata
            if raw_metadata is not None
            else {"policy": "require-run-as-non-root", "container_name": "app", "image": "library/nginx:latest"}
        ),
        collected_at=datetime(2026, 12, 22, 8, 0, 0),
    )


def _mock_ai_recommendation(finding_id: str, strategy: str = "context_enriched", model: str = "gemini-3.5-flash-lite") -> AIRecommendation:
    return AIRecommendation(
        finding_id=finding_id,
        strategy_used=strategy,  # type: ignore[arg-type]
        model=model,
        root_cause="Container lacks runAsNonRoot.",
        yaml_fix="apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: workload-a-poor\n  namespace: compliance-test\n",
        impact_if_unfixed="Root compromise risk.",
        cis_references=["5.2.7"],
        urgency="soon",
        confidence=0.92,
        latency_ms=420.5,
        input_tokens=1100,
        output_tokens=600,
        estimated_cost_usd=estimate_cost_usd(model, 1100, 600),
    )


class TestTokenAndCostAccounting:
    def test_extract_usage_tokens_includes_thinking_tokens(self):
        resp = MagicMock()
        usage = MagicMock()
        usage.prompt_token_count = 1200
        usage.candidates_token_count = 450
        usage.thoughts_token_count = 350
        usage.total_token_count = 2000
        resp.usage_metadata = usage

        in_tok, out_tok = extract_usage_tokens(resp)
        assert in_tok == 1200
        assert out_tok == 800  # 450 + 350

    def test_extract_usage_tokens_fallback_to_total(self):
        resp = MagicMock()
        usage = MagicMock()
        usage.prompt_token_count = 500
        usage.candidates_token_count = None
        usage.thoughts_token_count = None
        usage.total_token_count = 900
        resp.usage_metadata = usage

        assert extract_usage_tokens(resp) == (500, 400)

    def test_estimate_cost_usd_for_models(self):
        # gemini-3.5-flash-lite: $0.30/1M in, $2.50/1M out
        cost = estimate_cost_usd("gemini-3.5-flash-lite", 1_000_000, 1_000_000)
        assert cost == pytest.approx(2.80)
        # gemini-3.8-flash: $0.75/1M in, $3.75/1M out
        assert estimate_cost_usd("models/gemini-3.8-flash", 1_000_000, 1_000_000) == pytest.approx(4.50)

    def test_parse_retry_delay_seconds_respects_google_retry_info(self):
        err = "429 RESOURCE_EXHAUSTED ... Please retry in 29.53s ... {'retryDelay': '29s'}"
        assert parse_retry_delay_seconds(err, default_delay=2.0) == pytest.approx(30.53)
        assert parse_retry_delay_seconds("503 UNAVAILABLE", default_delay=4.0) == pytest.approx(4.0)
        assert parse_retry_delay_seconds("retryDelay: '120s'", default_delay=2.0, max_delay=65.0) == 65.0

    @pytest.mark.asyncio
    async def test_recommend_captures_tokens_cost_and_enriches_prompt(self):
        rec = AIRecommender(api_key="test-key", model="gemini-3.5-flash-lite")
        captured_prompts: list[str] = []

        async def _fake_call(prompt: str):
            captured_prompts.append(prompt)
            resp = MagicMock()
            resp.text = json.dumps({
                "root_cause": "Uses latest tag",
                "yaml_fix": "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: workload-a-poor\n",
                "impact_if_unfixed": "Unpredictable deployments",
                "cis_references": ["5.5.1"],
                "urgency": "soon",
                "confidence": 0.9,
            })
            usage = MagicMock()
            usage.prompt_token_count = 1000
            usage.candidates_token_count = 300
            usage.thoughts_token_count = 200
            usage.total_token_count = 1500
            resp.usage_metadata = usage
            return resp

        rec._call_gemini = _fake_call  # type: ignore[method-assign]

        finding = UnifiedComplianceFinding(
            finding_id="KYV-disallow-latest-tag-59d5e4c1",
            source="kyverno",
            category=ComplianceCategory.SUPPLY_CHAIN,
            severity=Severity.HIGH,
            status=FindingStatus.FAIL,
            resource=K8sResource(kind="Deployment", name="workload-a-poor", namespace="compliance-test"),
            workload_kind="Deployment",
            workload_name="workload-a-poor",
            title="Policy violation: disallow-latest-tag",
            description="uses :latest",
            raw_metadata={"policy": "disallow-latest-tag", "container_name": "app", "image": "library/nginx:latest"},
        )

        basic = await rec.recommend(finding, strategy="basic")
        enriched = await rec.recommend(finding, strategy="context_enriched")

        assert basic.input_tokens == 1000
        assert basic.output_tokens == 500
        assert enriched.input_tokens == 1000
        assert basic.estimated_cost_usd == pytest.approx(estimate_cost_usd("gemini-3.5-flash-lite", 1000, 500))
        # context_enriched prompt chứa metadata thật; basic prompt không chứa khối reference context
        assert "library/nginx:latest" not in captured_prompts[0]
        assert "library/nginx:latest" in captured_prompts[1]
        assert "Container Name: app" in captured_prompts[1]
        assert "CIS Amazon EKS Benchmark v1.2.0" in captured_prompts[1]


class TestHealthCheckNoGeneration:
    @pytest.mark.asyncio
    async def test_health_check_uses_models_get_and_never_generates(self):
        rec = AIRecommender(api_key="test-key", model="gemini-3.5-flash-lite", health_cache_ttl=60.0)
        rec.client = MagicMock()
        rec.client.models.get.return_value = MagicMock(name="models/gemini-3.5-flash-lite")
        rec.client.models.generate_content.side_effect = AssertionError("health_check must NEVER call generate_content!")

        ok1 = await rec.health_check()
        ok2 = await rec.health_check()  # hit TTL cache
        assert ok1 is True
        assert ok2 is True
        assert rec.client.models.get.call_count == 1
        assert rec.client.models.generate_content.call_count == 0

        # force=True bypasses TTL cache
        ok3 = await rec.health_check(force=True)
        assert ok3 is True
        assert rec.client.models.get.call_count == 2


class TestRecommendationPersistenceCacheAndCSV:
    @pytest.mark.asyncio
    async def test_rule_and_ai_routes_persist_records_and_cache_by_scan_id(self, mock_cache):
        added: list[RecommendationRecord] = []

        rec_scan5 = _make_finding_record(db_id=10, scan_id=5)
        rec_scan6 = _make_finding_record(db_id=20, scan_id=6)
        rec_unknown = _make_finding_record(
            db_id=30,
            scan_id=6,
            finding_id="KYV-disallow-host-namespaces-9f1a2b3c",
            title="Policy violation: disallow-host-namespaces",
            description="Sharing host namespaces is disallowed",
            raw_metadata={"policy": "disallow-host-namespaces", "container_name": "app"},
        )

        by_id = {10: rec_scan5, 20: rec_scan6, 30: rec_unknown}

        class FakeSession:
            def add(self, obj):
                if getattr(obj, "id", None) is None:
                    obj.id = len(added) + 1
                added.append(obj)

            async def commit(self):
                return None

            async def rollback(self):
                return None

            async def execute(self, stmt):
                # Phân biệt query RecommendationRecord vs FindingRecord
                sql_str = str(stmt)
                res = MagicMock()
                if "FROM recommendations" in sql_str:
                    res.scalars.return_value.all.return_value = list(reversed(added))
                    return res
                # FindingRecord lookup by id
                params = stmt.compile().params
                target_id = next(iter(params.values()))
                res.scalar_one_or_none.return_value = by_id.get(target_id)
                return res

        fake_db = FakeSession()

        mock_ai = MagicMock()
        mock_ai.model = "gemini-3.5-flash-lite"
        mock_ai.recommend = AsyncMock(
            side_effect=[
                _mock_ai_recommendation(rec_scan5.finding_id, "context_enriched"),
                _mock_ai_recommendation(rec_scan6.finding_id, "context_enriched"),
                RuntimeError("429 quota exceeded"),
            ]
        )

        async def _override_db():
            yield fake_db

        app = FastAPI()
        app.include_router(rec_router, prefix="/api/v1")
        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_cache] = lambda: mock_cache
        app.dependency_overrides[get_rule_recommender] = lambda: RuleBasedRecommender()
        app.dependency_overrides[get_ai_recommender] = lambda: mock_ai

        with TestClient(app) as client:
            # 1. Rule hit -> persisted
            r_rule = client.get("/api/v1/findings/10/recommendation")
            assert r_rule.status_code == 200
            assert added[-1].rec_type == "rule"
            assert added[-1].rule_id == "WS-001"
            assert added[-1].scan_id == 5
            assert added[-1].error is None

            # 2. Rule miss -> persisted error & returns 404
            r_miss = client.get("/api/v1/findings/30/recommendation")
            assert r_miss.status_code == 404
            assert added[-1].rec_type == "rule"
            assert added[-1].error == "no_matching_rule"

            # 3. AI call on scan 5 -> cache miss -> persisted with tokens/cost
            r_ai1 = client.get("/api/v1/findings/10/ai-recommendation?strategy=context_enriched")
            assert r_ai1.status_code == 200
            assert r_ai1.json()["cached"] is False
            assert r_ai1.json()["input_tokens"] == 1100
            assert r_ai1.json()["output_tokens"] == 600
            assert mock_ai.recommend.call_count == 1
            assert added[-1].rec_type == "ai"
            assert added[-1].scan_id == 5
            assert added[-1].input_tokens == 1100

            # 4. Same scan 5 + same finding_id -> cache HIT (không gọi Gemini lần 2)
            r_ai1_cached = client.get("/api/v1/findings/10/ai-recommendation?strategy=context_enriched")
            assert r_ai1_cached.status_code == 200
            assert r_ai1_cached.json()["cached"] is True
            assert mock_ai.recommend.call_count == 1

            # 5. Same finding_id nhưng ở SCAN 6 mới -> cache MISS (không trả dữ liệu scan 5!)
            r_ai2 = client.get("/api/v1/findings/20/ai-recommendation?strategy=context_enriched")
            assert r_ai2.status_code == 200
            assert r_ai2.json()["cached"] is False
            assert mock_ai.recommend.call_count == 2
            assert added[-1].scan_id == 6

            # 6. AI error -> persisted with error string & returns 502
            r_ai_err = client.get("/api/v1/findings/30/ai-recommendation?strategy=basic")
            assert r_ai_err.status_code == 502
            assert added[-1].rec_type == "ai"
            assert "429 quota exceeded" in (added[-1].error or "")

            # 7. Records JSON endpoint + summary metrics
            r_recs = client.get("/api/v1/recommendations/records")
            assert r_recs.status_code == 200
            body = r_recs.json()
            assert body["total"] == 5
            assert body["summary"]["ai:context_enriched"]["succeeded"] == 2
            assert body["summary"]["ai:context_enriched"]["cost_per_1000_calls_usd"] > 0
            assert body["summary"]["ai:basic"]["errors"] == 1

            # 8. CSV export endpoint
            r_csv = client.get("/api/v1/recommendations/export.csv")
            assert r_csv.status_code == 200
            assert "text/csv" in r_csv.headers["content-type"]
            csv_rows = list(csv.DictReader(io.StringIO(r_csv.text)))
            assert len(csv_rows) == 5
            assert {"scan_id", "input_tokens", "output_tokens", "estimated_cost_usd", "error", "latency_ms"}.issubset(
                csv_rows[0].keys()
            )


class TestAISummaryAndPlanScanIdCache:
    @pytest.mark.asyncio
    async def test_ai_summary_and_plan_invalidate_on_new_scan_id(self, mock_cache, monkeypatch):
        current_scan = {"id": 5}

        summary_obj = AISummary(
            overall_assessment="Scan assessment",
            risk_level="high",
            top_priorities=[
                PriorityFix(
                    finding_id="KYV-1",
                    title="Run as non-root",
                    severity="high",
                    fix_summary="Set runAsNonRoot",
                    estimated_effort="5m",
                )
            ],
            remediation_phases=[
                RemediationPhase(phase="immediate", description="Now", finding_ids=[], total_estimated_effort="0m")
            ],
            trend_prediction="stable",
            latency_ms=300.0,
            model="gemini-3.5-flash-lite",
            input_tokens=900,
            output_tokens=400,
            estimated_cost_usd=0.00127,
        )
        plan_obj = RemediationPlan(
            phases=[
                RemediationPhase(phase="this_sprint", description="High", finding_ids=["KYV-1"], total_estimated_effort="1h")
            ],
            total_findings=1,
            total_estimated_effort="1h",
            latency_ms=250.0,
            model="gemini-3.5-flash-lite",
            input_tokens=800,
            output_tokens=350,
            estimated_cost_usd=0.001115,
        )
        score_obj = ScoreResult(
            scan_id=5,
            overall_score=31.15,
            classification=Classification.POOR,
            domains=[DomainScore(domain=ComplianceCategory.WORKLOAD_SECURITY, score=15.0, weight=0.35)],
        )

        mock_rec = MagicMock()
        mock_rec.model = "gemini-3.5-flash-lite"
        mock_rec.generate_summary = AsyncMock(return_value=summary_obj)
        mock_rec.generate_remediation_plan = AsyncMock(return_value=plan_obj)

        async def _fake_scan_id(_db):
            return current_scan["id"]

        async def _fake_findings(_db, scan_id: int):
            return [_make_finding_record(scan_id=scan_id).to_unified()]

        async def _fake_score(_db, scan_id: int):
            return score_obj.model_copy(update={"scan_id": scan_id})

        async def _fake_trend(_db):
            return "stable"

        monkeypatch.setattr("app.api.routes.ai_analysis._get_latest_completed_cluster_scan_id", _fake_scan_id)
        monkeypatch.setattr("app.api.routes.ai_analysis._load_findings_for_scan", _fake_findings)
        monkeypatch.setattr("app.api.routes.ai_analysis._load_cluster_score_for_scan", _fake_score)
        monkeypatch.setattr("app.api.routes.ai_analysis._compute_cluster_trend", _fake_trend)

        fake_db = MagicMock()
        fake_db.commit = AsyncMock()

        async def _override_db():
            yield fake_db

        app = FastAPI()
        app.include_router(ai_router, prefix="/api/v1")
        app.dependency_overrides[get_db] = _override_db
        app.state.ai_recommender = mock_rec
        app.state.cache = mock_cache

        with TestClient(app) as client:
            # Scan 5 -> miss -> hit -> verify v2 key has scan:5 (NOT v1 or :latest)
            assert client.get("/api/v1/ai/summary").status_code == 200
            assert client.get("/api/v1/ai/summary").status_code == 200
            assert mock_rec.generate_summary.call_count == 1
            assert await mock_cache.get_json("ai:v2:summary:scan:5") is not None
            assert await mock_cache.get_json("ai:summary:scan:5") is None
            assert await mock_cache.get_json("ai:summary:latest") is None

            assert client.get("/api/v1/ai/remediation-plan").status_code == 200
            assert client.get("/api/v1/ai/remediation-plan").status_code == 200
            assert mock_rec.generate_remediation_plan.call_count == 1
            assert await mock_cache.get_json("ai:v2:remediation-plan:scan:5") is not None
            assert await mock_cache.get_json("ai:remediation-plan:scan:5") is None
            assert await mock_cache.get_json("ai:remediation-plan:latest") is None

            # Scan 6 mới -> phải bỏ qua cache của scan 5 và gọi Gemini lại!
            current_scan["id"] = 6
            assert client.get("/api/v1/ai/summary").status_code == 200
            assert mock_rec.generate_summary.call_count == 2
            assert await mock_cache.get_json("ai:v2:summary:scan:6") is not None

            assert client.get("/api/v1/ai/remediation-plan").status_code == 200
            assert mock_rec.generate_remediation_plan.call_count == 2
            assert await mock_cache.get_json("ai:v2:remediation-plan:scan:6") is not None
