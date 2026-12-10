"""
Audit 5.2 — thiếu dữ liệu KHÔNG được hiểu thành tuân thủ hoàn hảo.

Domain không có dữ liệu → status missing/error, score None (không phải 100).
Score có coverage (tỉ lệ trọng số domain có dữ liệu) và valid.
"""

from __future__ import annotations

import pytest

from app.models.finding import (
    ComplianceCategory,
    FindingStatus,
    FindingType,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.models.score import DomainStatus, ScoreScope, SourceState
from app.scorer.engine import ComplianceScorer

WS = ComplianceCategory.WORKLOAD_SECURITY
SC = ComplianceCategory.SUPPLY_CHAIN
PC = ComplianceCategory.PLATFORM_CONFIG
CS = ComplianceCategory.CLUSTER_SECURITY


def f(
    source,
    category,
    status,
    fid,
    severity=Severity.MEDIUM,
    ns="compliance-test",
    finding_type=FindingType.CHECK,
):
    return UnifiedComplianceFinding(
        finding_type=finding_type,
        finding_id=fid,
        source=source,
        category=category,
        severity=severity,
        status=status,
        resource=K8sResource(kind="Deployment", name="w", namespace=ns),
        title="t",
        description="d",
    )


def kyv_all_pass():
    return [
        f("kyverno", WS, FindingStatus.PASS, "K1"),
        f("kyverno", SC, FindingStatus.PASS, "K2"),
        f("kyverno", PC, FindingStatus.PASS, "K3"),
    ]


def trivy_clean():
    """3 check theo image của một report Trivy 0 CVE (P2): đều PASS."""
    return [
        f("trivy", SC, FindingStatus.PASS, f"TRV-IMG-{lvl}", severity=sev)
        for lvl, sev in (("CRITICAL", Severity.CRITICAL), ("HIGH", Severity.HIGH), ("MEDIUM", Severity.MEDIUM))
    ]


@pytest.fixture
def scorer():
    return ComplianceScorer()


def test_empty_findings_is_not_100(scorer):
    """`[]` trước đây cho 100 Excellent. Giờ: mọi domain missing, không có điểm."""
    r = scorer.calculate([], scan_id=1)
    assert r.overall_score is None
    assert r.classification is None
    assert r.coverage == 0.0
    assert r.valid is False
    for d in r.domains:
        assert d.status == DomainStatus.MISSING
        assert d.score is None


def test_source_error_marks_domain_error(scorer):
    r = scorer.calculate(
        kyv_all_pass(),
        scan_id=1,
        scope=ScoreScope.WORKLOAD,
        sources={"kyverno": SourceState.ERROR, "trivy": SourceState.OK},
    )
    assert r.get_domain(WS).status == DomainStatus.ERROR
    assert r.get_domain(WS).score is None
    assert r.get_domain(PC).status == DomainStatus.ERROR
    assert r.valid is False
    assert r.overall_score is None


def test_trivy_report_without_vulns_is_clean(scorer):
    """Report Trivy 0 CVE → 3 check theo image PASS → supply chain sạch thật (100)."""
    r = scorer.calculate(
        kyv_all_pass() + trivy_clean(),
        scan_id=1,
        scope=ScoreScope.WORKLOAD,
        sources={"kyverno": SourceState.OK, "trivy": SourceState.OK},
    )
    assert r.get_domain(SC).status == DomainStatus.OK
    assert r.get_domain(SC).score == 100.0
    assert r.get_domain(CS).status == DomainStatus.NOT_APPLICABLE
    assert r.coverage == 1.0
    assert r.valid is True
    assert r.overall_score == 100.0


def test_trivy_ok_without_image_checks_is_missing(scorer):
    """Trivy báo OK nhưng không có check nào cho phạm vi → missing, không phải 100."""
    r = scorer.calculate(
        kyv_all_pass(),
        scan_id=1,
        scope=ScoreScope.WORKLOAD,
        sources={"kyverno": SourceState.OK, "trivy": SourceState.OK},
    )
    assert r.get_domain(SC).status == DomainStatus.MISSING
    assert r.get_domain(SC).score is None
    assert r.valid is False


def test_vulnerabilities_are_not_scored_or_counted(scorer):
    """CVE là chi tiết của check theo image: không vào điểm, không vào bộ đếm (P2)."""
    cves = [
        f("trivy", SC, FindingStatus.FAIL, f"TRV-CVE-{i}", Severity.CRITICAL, finding_type=FindingType.VULNERABILITY)
        for i in range(50)
    ]
    r = scorer.calculate(
        kyv_all_pass() + trivy_clean() + cves,
        scan_id=1,
        scope=ScoreScope.WORKLOAD,
        sources={"kyverno": SourceState.OK, "trivy": SourceState.OK},
    )
    assert r.get_domain(SC).score == 100.0
    assert r.get_domain(SC).total_checks == 4
    assert r.total_findings == 6
    assert r.critical_violations == 0
    assert r.source_counts == {"kyverno": 3, "trivy": 3}


def test_trivy_missing_marks_supply_chain_missing(scorer):
    r = scorer.calculate(
        kyv_all_pass(),
        scan_id=1,
        scope=ScoreScope.WORKLOAD,
        sources={"kyverno": SourceState.OK, "trivy": SourceState.MISSING},
    )
    sc = r.get_domain(SC)
    assert sc.status == DomainStatus.MISSING
    assert sc.score is None
    assert r.valid is False
    # WS 0.35 + PC 0.10 có dữ liệu trên tổng 0.65 kỳ vọng
    assert r.coverage == pytest.approx(0.45 / 0.65, abs=1e-3)
    # Điểm tổng chỉ tính trên domain có dữ liệu, không cộng 100 cho domain thiếu
    assert r.overall_score == 100.0


def test_kyverno_without_results_for_domain_is_missing(scorer):
    """Kyverno báo cả pass/fail: không có kết quả nào cho domain → missing, không phải 100."""
    findings = [f("kyverno", WS, FindingStatus.FAIL, "K1", Severity.HIGH)]
    r = scorer.calculate(
        findings,
        scan_id=1,
        scope=ScoreScope.WORKLOAD,
        sources={"kyverno": SourceState.OK, "trivy": SourceState.OK},
    )
    assert r.get_domain(WS).status == DomainStatus.OK
    assert r.get_domain(PC).status == DomainStatus.MISSING
    assert r.get_domain(SC).status == DomainStatus.MISSING
    assert r.valid is False


def test_cluster_scope_requires_kube_bench(scorer):
    r = scorer.calculate(
        kyv_all_pass() + trivy_clean(),
        scan_id=1,
        scope=ScoreScope.CLUSTER,
        sources={"kyverno": SourceState.OK, "trivy": SourceState.OK, "kube-bench": SourceState.MISSING},
    )
    assert r.get_domain(CS).status == DomainStatus.MISSING
    assert r.get_domain(CS).score is None
    assert r.valid is False
    assert r.coverage == pytest.approx(0.65, abs=1e-3)


def test_inferred_sources_when_not_given(scorer):
    """Không truyền sources: nguồn chỉ được coi là có dữ liệu khi có finding."""
    r = scorer.calculate(kyv_all_pass(), scan_id=1, scope=ScoreScope.WORKLOAD)
    # Không có finding Trivy nào → không biết Trivy đã quét → missing
    assert r.get_domain(SC).status == DomainStatus.MISSING
    assert r.sources == {"kyverno": SourceState.OK, "trivy": SourceState.MISSING}


def test_infrastructure_scope_only_expects_cluster_security(scorer):
    findings = [
        f("kube-bench", CS, FindingStatus.PASS, "CIS-3.1.1", ns=None),
        f("kube-bench", CS, FindingStatus.FAIL, "CIS-3.2.4", Severity.HIGH, ns=None),
    ]
    r = scorer.calculate(
        findings,
        scan_id=1,
        scope=ScoreScope.INFRASTRUCTURE,
        sources={"kube-bench": SourceState.OK},
    )
    assert r.get_domain(CS).status == DomainStatus.OK
    assert r.get_domain(CS).score == 45.0  # 50% pass - 5 (1 HIGH)
    for cat in (WS, SC, PC):
        assert r.get_domain(cat).status == DomainStatus.NOT_APPLICABLE
    assert r.valid is True
    assert r.overall_score == 45.0
