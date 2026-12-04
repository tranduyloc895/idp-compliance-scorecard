"""
Audit 5.3 — điểm riêng cho từng workload; điểm hạ tầng (kube-bench,
ClusterPolicyReport) tách khỏi điểm workload/namespace.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.collector.aggregator import ComplianceAggregator
from app.models.finding import ComplianceCategory, FindingStatus, RawFinding
from app.models.score import DomainStatus, ScoreScope
from app.normalizer.mapper import NormalizerMapper, merge_duplicates
from app.scorer.scopes import build_scores
from app.scorer.workloads import resolve_workload

SCENARIO = Path(__file__).parents[2] / "fixtures" / "scenario-abc"
NS = "compliance-test"
A, B, C = "workload-a-poor", "workload-b-excellent", "workload-c-fair"


async def _pipeline(fixtures_dir: Path, namespace=None, scan_id=1):
    collected = await ComplianceAggregator(None, fixtures_dir=str(fixtures_dir)).collect_all(namespace)
    unified = merge_duplicates(NormalizerMapper().normalize_all(collected.findings))
    return build_scores(unified, collected.sources, scan_id, namespace), unified


# ── workload resolution ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "kind,name,expected",
    [
        ("Deployment", "workload-a-poor", ("Deployment", "workload-a-poor")),
        ("ReplicaSet", "workload-a-poor-6d8c9f7b5d", ("Deployment", "workload-a-poor")),
        ("Pod", "workload-a-poor-6d8c9f7b5d-x7k2p", ("Deployment", "workload-a-poor")),
        ("Pod", "orders-postgres-0", ("StatefulSet", "orders-postgres")),
        ("Job", "kube-bench-29420160", ("CronJob", "kube-bench")),
        ("Pod", "kube-bench-29420160-qz8vw", ("CronJob", "kube-bench")),
        # Tên có nguyên âm không phải pod-template-hash → giữ nguyên
        ("ReplicaSet", "my-backend", ("ReplicaSet", "my-backend")),
        ("StatefulSet", "loki", ("StatefulSet", "loki")),
    ],
)
def test_resolve_workload(kind, name, expected):
    assert resolve_workload(kind, name) == expected


def _kyv_raw(kind, name, rule, result):
    return RawFinding(
        source="kyverno",
        raw_data={
            "policy": "require-run-as-non-root",
            "rule": rule,
            "result": result,
            "severity": "high",
            "resource_kind": kind,
            "resource_name": name,
            "resource_namespace": NS,
        },
    )


def test_kyverno_same_check_on_deployment_and_pod_is_one_finding():
    """Kyverno báo cùng policy trên Deployment (autogen-*), ReplicaSet và Pod → 1 finding/workload."""
    raw = [
        _kyv_raw("Deployment", A, "autogen-run-as-non-root", "pass"),
        _kyv_raw("ReplicaSet", f"{A}-6d8c9f7b5d", "autogen-run-as-non-root", "pass"),
        _kyv_raw("Pod", f"{A}-6d8c9f7b5d-x7k2p", "run-as-non-root", "fail"),
    ]
    merged = merge_duplicates(NormalizerMapper().normalize_all(raw))
    assert len(merged) == 1
    only = merged[0]
    assert only.status == FindingStatus.FAIL  # giữ kết quả xấu nhất
    assert (only.workload_kind, only.workload_name) == ("Deployment", A)


def test_stale_replicaset_does_not_mask_fix_after_rollout():
    """Lab 3: sau rollout, ReplicaSet cũ (0 replica) vẫn có report fail → không được che bản sửa."""
    raw = [
        _kyv_raw("Deployment", A, "autogen-deny-privilege-escalation", "pass"),
        _kyv_raw("ReplicaSet", f"{A}-857d7669b6", "autogen-deny-privilege-escalation", "fail"),  # revision cũ
        _kyv_raw("ReplicaSet", f"{A}-5c7d775d9", "autogen-deny-privilege-escalation", "pass"),
        _kyv_raw("Pod", f"{A}-5c7d775d9-9chkz", "deny-privilege-escalation", "pass"),
    ]
    merged = merge_duplicates(NormalizerMapper().normalize_all(raw))
    assert len(merged) == 1
    assert merged[0].status == FindingStatus.PASS
    assert merged[0].resource.kind == "Deployment"


def test_deployment_fail_still_wins_over_replicaset_pass():
    raw = [
        _kyv_raw("Deployment", A, "autogen-run-as-non-root", "fail"),
        _kyv_raw("ReplicaSet", f"{A}-5c7d775d9", "autogen-run-as-non-root", "pass"),
    ]
    merged = merge_duplicates(NormalizerMapper().normalize_all(raw))
    assert [f.status for f in merged] == [FindingStatus.FAIL]


def test_replicasets_without_deployment_result_keep_worst():
    """Không có kết quả cấp Deployment → không bỏ gì, vẫn giữ kết quả xấu nhất."""
    raw = [
        _kyv_raw("ReplicaSet", f"{A}-857d7669b6", "autogen-run-as-non-root", "fail"),
        _kyv_raw("ReplicaSet", f"{A}-5c7d775d9", "autogen-run-as-non-root", "pass"),
    ]
    merged = merge_duplicates(NormalizerMapper().normalize_all(raw))
    assert [f.status for f in merged] == [FindingStatus.FAIL]


def test_kyverno_finding_id_is_stable_across_rollouts():
    """ID theo workload, không theo tên Pod/ReplicaSet → so sánh được trước/sau khi sửa."""
    m = NormalizerMapper()
    old = m.normalize(_kyv_raw("Pod", f"{A}-6d8c9f7b5d-x7k2p", "run-as-non-root", "fail"))
    new = m.normalize(_kyv_raw("Pod", f"{A}-5b7d9c6f84-q2w4z", "run-as-non-root", "fail"))
    assert old.finding_id == new.finding_id


# ── scenario A/B/C ───────────────────────────────────────────────────────────


async def test_namespace_scan_gives_three_workload_scores():
    result, _ = await _pipeline(SCENARIO, NS)
    by_scope = {}
    for s in result.scores:
        by_scope.setdefault(s.scope, []).append(s)

    assert len(by_scope[ScoreScope.NAMESPACE]) == 1
    assert len(by_scope[ScoreScope.INFRASTRUCTURE]) == 1
    workloads = {s.workload_name: s for s in by_scope[ScoreScope.WORKLOAD]}
    assert set(workloads) == {A, B, C}
    for s in workloads.values():
        assert s.namespace == NS
        assert s.workload_kind == "Deployment"
        assert s.valid, (s.workload_name, s.sources, [(d.domain, d.status) for d in s.domains])
        assert set(s.source_counts) <= {"kyverno", "trivy"}
        assert s.get_domain(ComplianceCategory.CLUSTER_SECURITY).status == DomainStatus.NOT_APPLICABLE

    assert workloads[A].overall_score < workloads[C].overall_score < workloads[B].overall_score
    assert workloads[B].overall_score == 100.0
    assert result.valid


async def test_infrastructure_separated_from_workloads():
    result, _ = await _pipeline(SCENARIO, NS)
    infra = next(s for s in result.scores if s.scope == ScoreScope.INFRASTRUCTURE)
    ns_score = next(s for s in result.scores if s.scope == ScoreScope.NAMESPACE)
    assert infra.namespace is None
    assert set(infra.source_counts) == {"kube-bench"}
    assert "kube-bench" not in ns_score.source_counts
    assert infra.get_domain(ComplianceCategory.CLUSTER_SECURITY).status == DomainStatus.OK


async def test_cluster_scan_has_cluster_scope_with_all_sources():
    result, _ = await _pipeline(SCENARIO, None)
    cluster = [s for s in result.scores if s.scope == ScoreScope.CLUSTER]
    assert len(cluster) == 1
    c = cluster[0]
    assert c.namespace is None
    assert set(c.source_counts) == {"kyverno", "trivy", "kube-bench"}
    assert c.valid and c.coverage == 1.0
    assert not any(s.scope == ScoreScope.NAMESPACE for s in result.scores)
    assert {s.workload_name for s in result.scores if s.scope == ScoreScope.WORKLOAD} == {A, B, C}


async def test_findings_are_attributed_to_workloads():
    _, unified = await _pipeline(SCENARIO, NS)
    trivy_a = [f for f in unified if f.source == "trivy" and f.workload_name == A]
    assert trivy_a, "Trivy ReplicaSet phải quy về Deployment workload-a-poor"
    assert all(f.workload_kind == "Deployment" for f in trivy_a)
    bench = [f for f in unified if f.source == "kube-bench"]
    assert bench and all(f.workload_name is None for f in bench)


async def test_missing_trivy_reports_invalidate_scan(tmp_path):
    for name in ("policyreports.json", "kubebench.json"):
        shutil.copy(SCENARIO / name, tmp_path / name)
    result, _ = await _pipeline(tmp_path, NS)
    assert result.valid is False
    b = next(s for s in result.scores if s.workload_name == B)
    assert b.get_domain(ComplianceCategory.SUPPLY_CHAIN).status == DomainStatus.MISSING
    assert b.valid is False


async def test_all_sources_empty_gives_no_score(tmp_path):
    result, _ = await _pipeline(tmp_path, None)
    assert result.valid is False
    cluster = next(s for s in result.scores if s.scope == ScoreScope.CLUSTER)
    assert cluster.overall_score is None
    assert all(d.status == DomainStatus.MISSING for d in cluster.domains)
    assert not any(s.scope == ScoreScope.WORKLOAD for s in result.scores)


def test_namespace_scan_does_not_require_kube_bench():
    """Scan namespace hợp lệ khi Kyverno + Trivy có dữ liệu; kube-bench chỉ ảnh hưởng điểm hạ tầng."""
    from app.collector.base import SourceResult, SourceStatus
    from app.scorer.scopes import scan_is_valid

    ok = SourceResult(source="x", status=SourceStatus.OK, reports=1)
    empty = SourceResult(source="x", status=SourceStatus.EMPTY)
    assert scan_is_valid({"kyverno": ok, "trivy": ok, "kube-bench": empty}, NS)
    assert not scan_is_valid({"kyverno": ok, "trivy": ok, "kube-bench": empty}, None)

