"""GET /metrics và số liệu ghi sau mỗi lần quét, mỗi lần gọi Gemini."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app.api.routes.metrics import router
from app.collector.aggregator import ComplianceAggregator
from app.metrics import record_scan, record_scan_failure
from app.normalizer.mapper import NormalizerMapper, enrich_workload_metadata, merge_duplicates
from app.recommender.ai_recommender import AIRecommender
from app.scorer.scopes import build_scores

FIXTURES = Path(__file__).parents[2] / "fixtures" / "scenario-abc"


def value(name: str, **labels) -> float | None:
    return REGISTRY.get_sample_value(name, labels)


async def _scan(namespace: str | None = None):
    collected = await ComplianceAggregator(None, fixtures_dir=str(FIXTURES)).collect_all(namespace)
    findings = enrich_workload_metadata(
        merge_duplicates(NormalizerMapper().normalize_all(collected.findings)), collected.workloads
    )
    return findings, collected, build_scores(findings, collected.sources, 1, namespace)


@pytest.mark.asyncio
async def test_scan_metrics_match_the_scores():
    _, collected, scan = await _scan()
    before = value("compliance_scans_total", result="valid") or 0
    record_scan(valid=scan.valid, duration_s=0.4, finished_at=1000.0, scores=scan.scores, sources=collected.sources)

    assert value("compliance_scans_total", result="valid") == before + 1
    assert value("compliance_last_scan_timestamp_seconds") == 1000.0
    assert value("compliance_source_up", source="kyverno") == 1
    for s in scan.scores:
        got = value(
            "compliance_score", scope=s.scope.value, workload_namespace=s.namespace or "", workload=s.workload_name or ""
        )
        assert got == s.overall_score
    cluster = scan.scores[0]
    assert value("compliance_failed_checks", severity="high") == sum(d.high_count for d in cluster.domains)


@pytest.mark.asyncio
async def test_invalid_score_and_removed_workload_disappear():
    _, collected, scan = await _scan()
    common = dict(duration_s=0.1, finished_at=1.0, sources=collected.sources)
    record_scan(valid=True, scores=scan.scores, **common)
    key = dict(scope="workload", workload_namespace="compliance-test", workload="workload-a-poor")
    assert value("compliance_score", **key) is not None

    broken = [s.model_copy(update={"valid": False}) if s.workload_name == "workload-a-poor" else s for s in scan.scores]
    record_scan(valid=False, scores=broken, **common)
    assert value("compliance_score", **key) is None

    gone = [s for s in scan.scores if s.workload_name != "workload-c-fair"]
    record_scan(valid=True, scores=gone, **common)
    assert value("compliance_score", **{**key, "workload": "workload-c-fair"}) is None


def test_failed_scan_is_counted():
    before = value("compliance_scans_total", result="failed") or 0
    record_scan_failure(0.2)
    assert value("compliance_scans_total", result="failed") == before + 1


@pytest.mark.asyncio
async def test_gemini_calls_report_tokens_and_errors():
    findings, _, _ = await _scan("compliance-test")
    rec = AIRecommender.__new__(AIRecommender)
    rec.model, rec.max_retries, rec.retry_base_delay = "gemini-3.5-flash-lite", 1, 0
    payload = {
        "root_cause": "r", "yaml_fix": "a: 1", "impact_if_unfixed": "i",
        "cis_references": [], "urgency": "soon", "confidence": 0.9,
    }
    response = SimpleNamespace(
        text=json.dumps(payload),
        usage_metadata=SimpleNamespace(
            prompt_token_count=100, candidates_token_count=20, thoughts_token_count=0, total_token_count=120
        ),
    )
    rec.client = MagicMock()
    rec.client.models.generate_content.return_value = response
    ok = value("compliance_ai_requests_total", operation="basic", result="ok") or 0
    tokens = value("compliance_ai_tokens_total", direction="input") or 0
    await rec.recommend(findings[0], strategy="basic")
    assert value("compliance_ai_requests_total", operation="basic", result="ok") == ok + 1
    assert value("compliance_ai_tokens_total", direction="input") == tokens + 100

    rec.client.models.generate_content.side_effect = RuntimeError("boom")
    errors = value("compliance_ai_requests_total", operation="basic", result="error") or 0
    with pytest.raises(RuntimeError):
        await rec.recommend(findings[0], strategy="basic")
    assert value("compliance_ai_requests_total", operation="basic", result="error") == errors + 1


def test_metrics_endpoint():
    app = FastAPI()
    app.include_router(router)
    r = TestClient(app).get("/metrics")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    assert "compliance_scans_total" in r.text and "compliance_ai_request_duration_seconds_bucket" in r.text


@pytest.mark.asyncio
async def test_kyverno_title_follows_the_result():
    findings, _, _ = await _scan("compliance-test")
    titles = {(f.status.value, f.title.split(":")[0]) for f in findings if f.source == "kyverno"}
    assert titles == {("fail", "Policy violation"), ("pass", "Policy passed")}
