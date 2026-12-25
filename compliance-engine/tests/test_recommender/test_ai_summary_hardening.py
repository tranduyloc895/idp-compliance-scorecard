"""
Regression & hardening tests for AI Executive Summary, Remediation Plan, and Batch Analyze
(Session 8 — PR 1 `fix/ai-summary-inputs`, audit 5.4).

Covers:
  1. 21 Critical findings stored after 15 Medium findings in DB still appear first in prompt
     and severity counter reports 21 Critical (matching /scores, excluding CVE vulnerabilities).
  2. A single policy repeated 87 times across workloads is grouped into 1 line with affected
     workload count + workload/namespace names without pushing other policies out of prompt.
  3. Server populates `generated_at` and `trend_prediction` (removed from Gemini schema);
     model-supplied values are ignored; `severity` normalized lowercase; hallucinated
     `finding_id`s stripped and logged.
  4. Shared cluster-wide scan selection (`namespace_filter IS NULL`, `scope=cluster`):
     newer namespace scans never hijack `/ai/summary`, `/ai/remediation-plan`, or
     `/ai/batch-analyze` (when `scan_id` is omitted); 404 when no cluster scan exists.
  5. Invalid cluster scans (`valid=false`) pass coverage & incomplete-data warning into prompt
     (matching `/scores` semantics), and `trend_prediction` is `null` when < 2 valid cluster scans.
  6. Cache key prefix bumped (`ai:v2:...`) so stale v1 cache entries are never served.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db
from app.api.routes.ai_analysis import router as ai_router
from app.database import Base
from app.models.finding import (
    ComplianceCategory,
    FindingRecord,
    FindingStatus,
    FindingType,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.models.recommendation import AIRecommendation
from app.models.scan import ScanRecord
from app.models.score import (
    Classification,
    DomainScore,
    DomainStatus,
    ScoreRecord,
    ScoreResult,
    ScoreScope,
    SourceState,
)
from app.recommender.ai_recommender import AIRecommender


class _SyncAsAsyncSession:
    """Thin async adapter over a real SQLAlchemy Session backed by in-memory SQLite."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, obj) -> None:
        self._session.add(obj)

    async def execute(self, stmt):
        return self._session.execute(stmt)

    async def commit(self) -> None:
        self._session.commit()

    async def rollback(self) -> None:
        self._session.rollback()


@pytest.fixture
def sqlite_async_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    sync_session = factory()
    try:
        yield sync_session, _SyncAsAsyncSession(sync_session)
    finally:
        sync_session.close()
        engine.dispose()


def _make_cluster_score_result(
    scan_id: int,
    overall_score: float | None,
    *,
    valid: bool = True,
    coverage: float = 1.0,
    critical_violations: int = 0,
    high_violations: int = 0,
    total_findings: int = 10,
    total_failed: int = 5,
) -> ScoreResult:
    ws_status = DomainStatus.OK if valid else DomainStatus.ERROR
    return ScoreResult(
        scan_id=scan_id,
        overall_score=overall_score,
        classification=Classification.POOR if overall_score is not None else None,
        domains=[
            DomainScore(
                domain=ComplianceCategory.CLUSTER_SECURITY,
                status=DomainStatus.OK,
                score=28.75,
                weight=0.35,
                total_checks=5,
                passed=3,
                failed=2,
            ),
            DomainScore(
                domain=ComplianceCategory.WORKLOAD_SECURITY,
                status=ws_status,
                score=15.0 if valid else None,
                weight=0.35,
                total_checks=5 if valid else 0,
                passed=0,
                failed=5 if valid else 0,
            ),
        ],
        scope=ScoreScope.CLUSTER,
        namespace=None,
        coverage=coverage,
        valid=valid,
        sources={
            "kube-bench": SourceState.OK,
            "kyverno": SourceState.OK if valid else SourceState.ERROR,
            "trivy": SourceState.OK,
        },
        total_findings=total_findings,
        total_passed=max(0, total_findings - total_failed),
        total_failed=total_failed,
        critical_violations=critical_violations,
        high_violations=high_violations,
    )


@pytest.mark.asyncio
async def test_21_critical_after_15_medium_sorted_and_counted_excluding_cves():
    """
    21 Critical FAIL checks positioned AFTER 15 Medium FAIL checks in DB order
    must still enter the prompt ahead of Medium and count Critical=21 (not 0),
    while CVE (`finding_type=vulnerability`) rows are excluded from check counts.
    """
    findings: list[UnifiedComplianceFinding] = []

    # 15 Medium FAIL checks come first in DB order
    for i in range(15):
        findings.append(
            UnifiedComplianceFinding(
                finding_id=f"KYV-require-probes-{i:08x}",
                source="kyverno",
                category=ComplianceCategory.PLATFORM_CONFIG,
                severity=Severity.MEDIUM,
                status=FindingStatus.FAIL,
                finding_type=FindingType.CHECK,
                resource=K8sResource(kind="Deployment", name=f"med-svc-{i}", namespace="retail-store"),
                workload_kind="Deployment",
                workload_name=f"med-svc-{i}",
                title="Policy violation: require-probes",
                description="Missing liveness/readiness probe",
                raw_metadata={"policy": "require-probes"},
            )
        )

    # 21 Critical FAIL checks come AFTER Medium in DB order
    for i in range(21):
        findings.append(
            UnifiedComplianceFinding(
                finding_id=f"TRV-IMG-CRITICAL-{i:08x}",
                source="trivy",
                category=ComplianceCategory.SUPPLY_CHAIN,
                severity=Severity.CRITICAL,
                status=FindingStatus.FAIL,
                finding_type=FindingType.CHECK,
                resource=K8sResource(kind="Deployment", name=f"crit-svc-{i}", namespace="retail-store"),
                workload_kind="Deployment",
                workload_name=f"crit-svc-{i}",
                title="Image has no fixable CRITICAL vulnerabilities",
                description="Fixable CRITICAL CVEs present",
                raw_metadata={"check_level": "critical"},
            )
        )

    # 40 Critical CVE detail findings (vulnerability) — MUST NOT inflate Critical check count
    for i in range(40):
        findings.append(
            UnifiedComplianceFinding(
                finding_id=f"TRV-CVE-2026-{1000 + i:04d}-abcd1234",
                source="trivy",
                category=ComplianceCategory.SUPPLY_CHAIN,
                severity=Severity.CRITICAL,
                status=FindingStatus.FAIL,
                finding_type=FindingType.VULNERABILITY,
                resource=K8sResource(kind="Deployment", name="crit-svc-0", namespace="retail-store"),
                workload_kind="Deployment",
                workload_name="crit-svc-0",
                title=f"CVE-2026-{1000 + i:04d}",
                description="Detailed CVE record",
            )
        )

    score = _make_cluster_score_result(
        scan_id=5,
        overall_score=20.37,
        critical_violations=21,
        high_violations=0,
        total_findings=36,
        total_failed=36,
    )

    rec = AIRecommender(api_key="test-key")
    captured_prompts: list[str] = []

    async def _fake_call(prompt: str, schema):
        captured_prompts.append(prompt)
        resp = MagicMock()
        resp.text = json.dumps({
            "overall_assessment": "Critical supply chain issues detected across cluster.",
            "risk_level": "critical",
            "top_priorities": [
                {
                    "finding_id": "TRV-IMG-CRITICAL-00000000",
                    "title": "Fixable CRITICAL image CVEs",
                    "severity": "critical",
                    "fix_summary": "Rebuild patched base images",
                    "estimated_effort": "2h",
                }
            ],
            "remediation_phases": [
                {
                    "phase": "immediate",
                    "description": "Patch CRITICAL images",
                    "finding_ids": ["TRV-IMG-CRITICAL-00000000"],
                    "total_estimated_effort": "2h",
                }
            ],
        })
        return resp

    rec._call_gemini_with_schema = _fake_call  # type: ignore[method-assign]
    await rec.generate_summary(findings, score)

    assert len(captured_prompts) == 1
    prompt = captured_prompts[0]
    assert "Critical: 21" in prompt
    assert "Medium: 15" in prompt
    crit_pos = prompt.find("[CRITICAL]")
    med_pos = prompt.find("[MEDIUM]")
    assert crit_pos != -1 and med_pos != -1
    assert crit_pos < med_pos, "CRITICAL findings must appear before MEDIUM findings in prompt"


@pytest.mark.asyncio
async def test_one_policy_repeated_87_times_grouped_without_crowding_out_other_policies():
    """
    A policy failing on 87 workloads must collapse into a single grouped line
    carrying affected workload count + workload/namespace info so later policies
    are NOT pushed out of either Summary or Remediation Plan prompts.
    """
    findings: list[UnifiedComplianceFinding] = []

    # 87 repetitions of the same High policy first
    for i in range(87):
        findings.append(
            UnifiedComplianceFinding(
                finding_id=f"KYV-disallow-latest-tag-{i:08x}",
                source="kyverno",
                category=ComplianceCategory.SUPPLY_CHAIN,
                severity=Severity.HIGH,
                status=FindingStatus.FAIL,
                finding_type=FindingType.CHECK,
                resource=K8sResource(kind="Deployment", name=f"app-{i}", namespace="prod-apps"),
                workload_kind="Deployment",
                workload_name=f"app-{i}",
                title="Policy violation: disallow-latest-tag",
                description="Using :latest tag is disallowed",
                raw_metadata={"policy": "disallow-latest-tag"},
            )
        )

    # Distinct policies/checks that appear AFTER the 87 repetitions
    distinct_checks = [
        ("CIS-3.2.1", "kube-bench", ComplianceCategory.CLUSTER_SECURITY, Severity.HIGH, "Node", "eks-node-1", None, "CIS 3.2.1: anonymous auth"),
        ("CIS-3.2.2", "kube-bench", ComplianceCategory.CLUSTER_SECURITY, Severity.HIGH, "Node", "eks-node-1", None, "CIS 3.2.2: webhook authz"),
        ("KYV-require-run-as-non-root-0950b346", "kyverno", ComplianceCategory.WORKLOAD_SECURITY, Severity.HIGH, "Deployment", "workload-a-poor", "compliance-test", "Policy violation: require-run-as-non-root"),
        ("KYV-drop-all-capabilities-e1f78bd5", "kyverno", ComplianceCategory.WORKLOAD_SECURITY, Severity.HIGH, "Deployment", "workload-a-poor", "compliance-test", "Policy violation: drop-all-capabilities"),
        ("KYV-require-labels-a1bf7e3d", "kyverno", ComplianceCategory.PLATFORM_CONFIG, Severity.LOW, "Deployment", "workload-a-poor", "compliance-test", "Policy violation: require-labels"),
    ]
    for fid, src, cat, sev, kind, name, ns, title in distinct_checks:
        findings.append(
            UnifiedComplianceFinding(
                finding_id=fid,
                source=src,
                category=cat,
                severity=sev,
                status=FindingStatus.FAIL,
                finding_type=FindingType.CHECK,
                resource=K8sResource(kind=kind, name=name, namespace=ns),
                workload_kind=kind if ns else None,
                workload_name=name if ns else None,
                title=title,
                description=title,
            )
        )

    score = _make_cluster_score_result(
        scan_id=7,
        overall_score=25.0,
        high_violations=91,
        total_findings=92,
        total_failed=92,
    )

    rec = AIRecommender(api_key="test-key")
    summary_prompts: list[str] = []
    plan_prompts: list[str] = []

    async def _fake_call(prompt: str, schema):
        resp = MagicMock()
        if "executive summary" in prompt.lower():
            summary_prompts.append(prompt)
            resp.text = json.dumps({
                "overall_assessment": "Multiple high-severity violations.",
                "risk_level": "high",
                "top_priorities": [],
                "remediation_phases": [],
            })
        else:
            plan_prompts.append(prompt)
            resp.text = json.dumps({
                "phases": [],
                "total_estimated_effort": "4h",
            })
        return resp

    rec._call_gemini_with_schema = _fake_call  # type: ignore[method-assign]

    await rec.generate_summary(findings, score)
    await rec.generate_remediation_plan(findings)

    for label, p in (("summary", summary_prompts[0]), ("plan", plan_prompts[0])):
        # Only 1 line for disallow-latest-tag, mentioning 87 workloads + namespace/workload
        latest_lines = [ln for ln in p.splitlines() if "disallow-latest-tag" in ln]
        assert len(latest_lines) == 1, f"{label}: expected 1 grouped line, got {len(latest_lines)}"
        assert "87" in latest_lines[0], f"{label}: grouped line must show 87 affected workloads"
        assert "prod-apps" in latest_lines[0] and "app-0" in latest_lines[0]
        # None of the other distinct policies were pushed out!
        for expected_token in (
            "CIS-3.2.1",
            "CIS-3.2.2",
            "require-run-as-non-root",
            "drop-all-capabilities",
            "require-labels",
            "compliance-test",
            "workload-a-poor",
        ):
            assert expected_token in p, f"{label}: missing {expected_token} in prompt"


@pytest.mark.asyncio
async def test_server_overrides_generated_at_and_trend_and_filters_hallucinated_ids(caplog):
    """
    - `generated_at` and `trend_prediction` must NOT be in schema sent to Gemini.
    - Model-supplied `generated_at` and `trend_prediction` are ignored.
    - Uppercase `severity` from model is normalized to lowercase.
    - Fabricated `finding_id` not in input is dropped and logged.
    """
    findings = [
        UnifiedComplianceFinding(
            finding_id="KYV-require-run-as-non-root-0950b346",
            source="kyverno",
            category=ComplianceCategory.WORKLOAD_SECURITY,
            severity=Severity.HIGH,
            status=FindingStatus.FAIL,
            finding_type=FindingType.CHECK,
            resource=K8sResource(kind="Deployment", name="workload-a-poor", namespace="compliance-test"),
            workload_kind="Deployment",
            workload_name="workload-a-poor",
            title="Policy violation: require-run-as-non-root",
            description="Must not run as root",
        )
    ]
    score = _make_cluster_score_result(scan_id=9, overall_score=31.15, high_violations=1)

    rec = AIRecommender(api_key="test-key")
    captured_schemas: list[dict] = []
    captured_prompts: list[str] = []

    async def _fake_call(prompt: str, schema):
        captured_prompts.append(prompt)
        captured_schemas.append(schema.model_json_schema())
        resp = MagicMock()
        if "executive summary" in prompt.lower():
            resp.text = json.dumps({
                "overall_assessment": "Workload runs as root.",
                "risk_level": "high",
                "top_priorities": [
                    {
                        "finding_id": "KYV-require-run-as-non-root-0950b346",
                        "title": "Run as non-root",
                        "severity": "HIGH",
                        "fix_summary": "Set runAsNonRoot: true",
                        "estimated_effort": "10m",
                    },
                    {
                        "finding_id": "KYV-hallucinated-fake-id",
                        "title": "Invented finding",
                        "severity": "CRITICAL",
                        "fix_summary": "Bogus",
                        "estimated_effort": "5m",
                    },
                ],
                "remediation_phases": [
                    {
                        "phase": "this_sprint",
                        "description": "Fix high issues",
                        "finding_ids": [
                            "KYV-require-run-as-non-root-0950b346",
                            "KYV-hallucinated-phase-id",
                        ],
                        "total_estimated_effort": "10m",
                    }
                ],
                "trend_prediction": "declining",
                "generated_at": "2020-01-01T00:00:00Z",
            })
        else:
            resp.text = json.dumps({
                "phases": [
                    {
                        "phase": "this_sprint",
                        "description": "Fix high issues",
                        "finding_ids": [
                            "KYV-require-run-as-non-root-0950b346",
                            "KYV-fabricated-plan-id",
                        ],
                        "total_estimated_effort": "10m",
                    }
                ],
                "total_estimated_effort": "10m",
                "generated_at": "2020-01-01T00:00:00Z",
            })
        return resp

    rec._call_gemini_with_schema = _fake_call  # type: ignore[method-assign]

    before = datetime.now(UTC)
    with caplog.at_level(logging.WARNING):
        summary = await rec.generate_summary(findings, score)
        plan = await rec.generate_remediation_plan(findings)

    # 1. Schema sent to Gemini excludes generated_at and trend_prediction
    summary_schema_props = captured_schemas[0].get("properties", {})
    assert "generated_at" not in summary_schema_props
    assert "trend_prediction" not in summary_schema_props
    plan_schema_props = captured_schemas[1].get("properties", {})
    assert "generated_at" not in plan_schema_props

    # 2. Server-populated generated_at & trend_prediction (not 2020-01-01, not "declining")
    summary_ts = summary.generated_at if summary.generated_at.tzinfo else summary.generated_at.replace(tzinfo=UTC)
    assert summary_ts >= before
    assert summary.trend_prediction is None

    plan_ts = plan.generated_at if plan.generated_at.tzinfo else plan.generated_at.replace(tzinfo=UTC)
    assert plan_ts >= before

    # 3. Severity normalized to lowercase
    assert len(summary.top_priorities) == 1
    assert summary.top_priorities[0].finding_id == "KYV-require-run-as-non-root-0950b346"
    assert summary.top_priorities[0].severity == "high"

    # 4. Hallucinated finding_ids stripped from phases and logged
    assert summary.remediation_phases[0].finding_ids == ["KYV-require-run-as-non-root-0950b346"]
    assert plan.phases[0].finding_ids == ["KYV-require-run-as-non-root-0950b346"]
    assert any("finding_id" in rec_log.message for rec_log in caplog.records)


@pytest.mark.asyncio
async def test_routes_use_latest_cluster_scan_over_newer_namespace_scan_and_compute_trend(
    sqlite_async_db,
    mock_cache,
):
    """
    When Scan 3 (cluster, score=18.5) and Scan 5 (cluster, score=21.6) are followed by
    a newer Scan 6 (namespace='retail-store', score=7.98):
      - GET /ai/summary uses Scan 5 (score 21.6, NOT 7.98), sets scan_id=5, scope='cluster',
        computes trend_prediction='improving' from Scan 3 -> Scan 5, and caches under ai:v2:*
      - GET /ai/remediation-plan uses Scan 5 (scan_id=5, scope='cluster')
      - POST /ai/batch-analyze with omitted scan_id resolves findings from Scan 5
    """
    sync_db, async_db = sqlite_async_db

    # Scan 3: older valid cluster scan (score 18.5)
    scan3 = ScanRecord(id=3, status="completed", namespace_filter=None, valid=True, total_findings=10)
    score3 = ScoreRecord.from_score_result(_make_cluster_score_result(3, 18.5, valid=True, coverage=1.0))
    score3.scanned_at = datetime(2026, 12, 24, 3, 0, 0)

    # Scan 5: latest valid cluster scan (score 21.6)
    scan5 = ScanRecord(id=5, status="completed", namespace_filter=None, valid=True, total_findings=12)
    score5 = ScoreRecord.from_score_result(
        _make_cluster_score_result(5, 21.6, valid=True, coverage=1.0, critical_violations=1, high_violations=1)
    )
    score5.scanned_at = datetime(2026, 12, 24, 4, 0, 0)
    f5_cis = FindingRecord(
        scan_id=5,
        finding_id="CIS-3.2.1",
        source="kube-bench",
        category="cluster_security",
        severity="high",
        status="fail",
        finding_type="check",
        resource_kind="Node",
        resource_name="eks-node",
        resource_namespace=None,
        title="CIS 3.2.1 anonymous auth",
        description="Disable anonymous auth",
    )
    f5_crit = FindingRecord(
        scan_id=5,
        finding_id="TRV-IMG-CRITICAL-143595de",
        source="trivy",
        category="supply_chain",
        severity="critical",
        status="fail",
        finding_type="check",
        resource_kind="Deployment",
        resource_name="workload-c-fair",
        resource_namespace="compliance-test",
        workload_kind="Deployment",
        workload_name="workload-c-fair",
        title="Image has no fixable CRITICAL vulnerabilities",
        description="6 fixable CRITICAL CVEs",
    )

    # Scan 6: NEWER namespace-only scan (retail-store, score 7.98)
    scan6 = ScanRecord(id=6, status="completed", namespace_filter="retail-store", valid=True, total_findings=5)
    score6_res = _make_cluster_score_result(6, 7.98, valid=True, coverage=1.0)
    score6_res.scope = ScoreScope.NAMESPACE
    score6_res.namespace = "retail-store"
    score6 = ScoreRecord.from_score_result(score6_res)
    score6.scanned_at = datetime(2026, 12, 24, 4, 30, 0)
    f6_ns = FindingRecord(
        scan_id=6,
        finding_id="KYV-retail-only-aaaaaaaa",
        source="kyverno",
        category="workload_security",
        severity="medium",
        status="fail",
        finding_type="check",
        resource_kind="Deployment",
        resource_name="ui",
        resource_namespace="retail-store",
        workload_kind="Deployment",
        workload_name="ui",
        title="Policy violation: require-read-only-rootfs",
        description="Writable rootfs",
    )

    sync_db.add_all([scan3, score3, scan5, score5, f5_cis, f5_crit, scan6, score6, f6_ns])
    sync_db.commit()

    rec = AIRecommender(api_key="test-key")
    captured_summary_prompts: list[str] = []

    async def _fake_call_schema(prompt: str, schema):
        resp = MagicMock()
        if "executive summary" in prompt.lower():
            captured_summary_prompts.append(prompt)
            resp.text = json.dumps({
                "overall_assessment": "Cluster posture at 21.6/100.",
                "risk_level": "critical",
                "top_priorities": [
                    {
                        "finding_id": "TRV-IMG-CRITICAL-143595de",
                        "title": "Critical image CVEs",
                        "severity": "CRITICAL",
                        "fix_summary": "Upgrade base image",
                        "estimated_effort": "1h",
                    }
                ],
                "remediation_phases": [],
            })
        else:
            resp.text = json.dumps({
                "phases": [
                    {
                        "phase": "immediate",
                        "description": "Fix critical image",
                        "finding_ids": ["TRV-IMG-CRITICAL-143595de"],
                        "total_estimated_effort": "1h",
                    }
                ],
                "total_estimated_effort": "1h",
            })
        return resp

    rec._call_gemini_with_schema = _fake_call_schema  # type: ignore[method-assign]
    rec.recommend = AsyncMock(
        return_value=AIRecommendation(
            finding_id="CIS-3.2.1",
            strategy_used="context_enriched",
            model="gemini-3.5-flash-lite",
            root_cause="Anonymous auth enabled",
            yaml_fix="apiVersion: node.eks.aws/v1alpha1\nkind: NodeConfig\n",
            impact_if_unfixed="Unauthenticated kubelet access",
            cis_references=["3.2.1"],
            urgency="soon",
            confidence=0.95,
            latency_ms=310.0,
        )
    )

    # Pre-seed stale v1 cache entry for scan 5 to ensure v2 prefix ignores it
    await mock_cache.set_json("ai:summary:scan:5", {"overall_assessment": "STALE_V1", "risk_level": "low"})

    async def _override_db():
        yield async_db

    app = FastAPI()
    app.include_router(ai_router, prefix="/api/v1")
    app.dependency_overrides[get_db] = _override_db
    app.state.ai_recommender = rec
    app.state.cache = mock_cache

    with TestClient(app) as client:
        r_sum = client.get("/api/v1/ai/summary")
        assert r_sum.status_code == 200
        body = r_sum.json()
        assert body["overall_assessment"] != "STALE_V1"
        assert body["scan_id"] == 5
        assert body["scope"] == "cluster"
        assert body["valid"] is True
        assert body["coverage"] == 1.0
        assert body["trend_prediction"] == "improving"
        assert body["top_priorities"][0]["severity"] == "critical"

        assert "21.6" in captured_summary_prompts[0]
        assert "7.98" not in captured_summary_prompts[0]
        assert "8.0/100" not in captured_summary_prompts[0]
        assert "KYV-retail-only-aaaaaaaa" not in captured_summary_prompts[0]
        assert await mock_cache.get_json("ai:v2:summary:scan:5") is not None

        r_plan = client.get("/api/v1/ai/remediation-plan")
        assert r_plan.status_code == 200
        plan_body = r_plan.json()
        assert plan_body["scan_id"] == 5
        assert plan_body["scope"] == "cluster"
        assert await mock_cache.get_json("ai:v2:remediation-plan:scan:5") is not None

        # batch-analyze without scan_id must look up Scan 5 (cluster), finding CIS-3.2.1
        r_batch = client.post("/api/v1/ai/batch-analyze", json={"finding_ids": ["CIS-3.2.1"]})
        assert r_batch.status_code == 200
        assert r_batch.json()["successful"] == 1


@pytest.mark.asyncio
async def test_routes_404_without_cluster_scan_and_invalid_scan_records_coverage_and_null_trend(
    sqlite_async_db,
):
    """
    - When only namespace scans exist, /ai/summary, /ai/remediation-plan, and /ai/batch-analyze
      (without scan_id) return 404 with a clear cluster-wide scan message.
    - When a single invalid cluster scan (`valid=false`, `coverage=0.35`) exists, prompt includes
      coverage and marks score as incomplete/invalid, and `trend_prediction` is `null`.
    """
    sync_db, async_db = sqlite_async_db

    ns_scan = ScanRecord(id=1, status="completed", namespace_filter="compliance-test", valid=True, total_findings=3)
    ns_finding = FindingRecord(
        scan_id=1,
        finding_id="KYV-ns-11111111",
        source="kyverno",
        category="workload_security",
        severity="high",
        status="fail",
        finding_type="check",
        resource_kind="Deployment",
        resource_name="workload-a-poor",
        resource_namespace="compliance-test",
        title="Policy violation: require-run-as-non-root",
        description="root",
    )
    sync_db.add_all([ns_scan, ns_finding])
    sync_db.commit()

    rec = AIRecommender(api_key="test-key")
    captured_prompts: list[str] = []

    async def _fake_call_schema(prompt: str, schema):
        captured_prompts.append(prompt)
        resp = MagicMock()
        resp.text = json.dumps({
            "overall_assessment": "Incomplete cluster scan due to collector error.",
            "risk_level": "high",
            "top_priorities": [],
            "remediation_phases": [],
        })
        return resp

    rec._call_gemini_with_schema = _fake_call_schema  # type: ignore[method-assign]

    async def _override_db():
        yield async_db

    app = FastAPI()
    app.include_router(ai_router, prefix="/api/v1")
    app.dependency_overrides[get_db] = _override_db
    app.state.ai_recommender = rec
    app.state.cache = None

    with TestClient(app) as client:
        for method, path, payload in (
            ("GET", "/api/v1/ai/summary", None),
            ("GET", "/api/v1/ai/remediation-plan", None),
            ("POST", "/api/v1/ai/batch-analyze", {"finding_ids": ["KYV-ns-11111111"]}),
        ):
            resp = client.request(method, path, json=payload)
            assert resp.status_code == 404, (path, resp.text)
            assert "cluster" in resp.json()["detail"].lower()

        # Now add a single INVALID cluster scan (valid=False, coverage=0.35, partial=29.0)
        inv_scan = ScanRecord(id=2, status="completed", namespace_filter=None, valid=False, total_findings=2)
        inv_score = ScoreRecord.from_score_result(
            _make_cluster_score_result(2, 29.0, valid=False, coverage=0.35, high_violations=1, total_findings=2, total_failed=1)
        )
        inv_finding = FindingRecord(
            scan_id=2,
            finding_id="CIS-3.2.1",
            source="kube-bench",
            category="cluster_security",
            severity="high",
            status="fail",
            finding_type="check",
            resource_kind="Node",
            resource_name="eks-node",
            resource_namespace=None,
            title="CIS 3.2.1 anonymous auth",
            description="Disable anonymous auth",
        )
        sync_db.add_all([inv_scan, inv_score, inv_finding])
        sync_db.commit()

        r_inv = client.get("/api/v1/ai/summary")
        assert r_inv.status_code == 200
        inv_body = r_inv.json()
        assert inv_body["scan_id"] == 2
        assert inv_body["valid"] is False
        assert inv_body["coverage"] == pytest.approx(0.35)
        assert inv_body["trend_prediction"] is None

        assert "35%" in captured_prompts[0] or "0.35" in captured_prompts[0]
        assert "valid=false" in captured_prompts[0].lower() or "incomplete" in captured_prompts[0].lower()
        assert "29.0/100" not in captured_prompts[0]

