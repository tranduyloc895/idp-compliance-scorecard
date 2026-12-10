"""COLLECTOR_MODE=fixtures: aggregator đọc file JSON scenario A/B/C, không cần cluster."""

from __future__ import annotations

from pathlib import Path

from app.collector.aggregator import ComplianceAggregator
from app.collector.base import SourceStatus

SCENARIO = Path(__file__).parents[2] / "fixtures" / "scenario-abc"


async def test_fixture_aggregator_collects_all_three_sources():
    agg = ComplianceAggregator(None, fixtures_dir=str(SCENARIO))
    collected = await agg.collect_all()
    raw = collected.findings
    assert all(s.status == SourceStatus.OK for s in collected.sources.values())
    sources = {r.source for r in raw}
    assert sources == {"kyverno", "trivy", "kube-bench"}
    # 3 workload x 8 policy + 5 CVE + 5 CIS + 3 VulnerabilityReport x 3 check theo image (P2)
    assert len(raw) == 24 + 5 + 5 + 3 * 3


async def test_fixture_namespace_filter():
    agg = ComplianceAggregator(None, fixtures_dir=str(SCENARIO))
    collected = await agg.collect_all("other-namespace")
    # kube-bench luôn cluster-wide; Kyverno/Trivy bị lọc hết → không có report (empty)
    assert {r.source for r in collected.findings} == {"kube-bench"}
    assert collected.sources["trivy"].status == SourceStatus.EMPTY
    assert collected.sources["kyverno"].status == SourceStatus.EMPTY


# Điểm theo workload A/B/C: tests/test_scorer/test_scopes.py (audit 5.3)

