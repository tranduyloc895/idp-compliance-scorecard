"""
Dựng các ScoreResult của một scan theo đơn vị chấm điểm (audit 5.3).

Scan cluster-wide (namespace=None):
  - cluster        mọi finding (Kyverno + Trivy + kube-bench)
  - infrastructure kube-bench + ClusterPolicyReport (finding không có namespace)
  - workload × N   mỗi workload có report (Kyverno / Trivy)
Scan một namespace:
  - namespace      finding namespaced của namespace đó (KHÔNG gồm kube-bench)
  - infrastructure như trên (tách riêng, không trộn vào điểm namespace/workload)
  - workload × N   các workload trong namespace

Trạng thái nguồn cho từng phạm vi (audit 5.2):
  error   nguồn lỗi khi thu thập
  missing nguồn không có report nào phủ phạm vi này
  ok      có dữ liệu
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from app.collector.base import SourceResult, SourceStatus
from app.models.finding import UnifiedComplianceFinding
from app.models.score import ScoreResult, ScoreScope, SourceState
from app.scorer.engine import ComplianceScorer
from app.scorer.workloads import workload_of

# Nguồn bắt buộc để scan được coi là hợp lệ
REQUIRED_SCAN_SOURCES = {
    "cluster": ("kyverno", "trivy", "kube-bench"),
    # Scan namespace chấm workload; kube-bench chỉ ảnh hưởng điểm hạ tầng.
    "namespace": ("kyverno", "trivy"),
}

WorkloadKey = tuple[str, str, str]  # (namespace, kind, name)


@dataclass
class ScanScores:
    scores: list[ScoreResult] = field(default_factory=list)
    valid: bool = False


def scan_is_valid(sources: dict[str, SourceResult], namespace: Optional[str]) -> bool:
    required = REQUIRED_SCAN_SOURCES["namespace" if namespace else "cluster"]
    return all(s in sources and sources[s].status == SourceStatus.OK for s in required)


def _state(src: Optional[SourceResult], covered: bool = True) -> SourceState:
    if src is None:
        return SourceState.MISSING
    if src.status == SourceStatus.ERROR:
        return SourceState.ERROR
    if src.status == SourceStatus.EMPTY or not covered:
        return SourceState.MISSING
    return SourceState.OK


def _covered_workloads(src: Optional[SourceResult]) -> set[WorkloadKey]:
    if src is None:
        return set()
    keys: set[WorkloadKey] = set()
    for ns, kind, name in src.covered:
        w = workload_of(kind, name, ns)
        if w:
            keys.add((ns, w[0], w[1]))
    return keys


def build_scores(
    findings: list[UnifiedComplianceFinding],
    sources: dict[str, SourceResult],
    scan_id: int,
    namespace: Optional[str],
) -> ScanScores:
    """Tính mọi ScoreResult của scan. `findings` đã normalize + merge_duplicates."""
    scorer = ComplianceScorer()
    kyv, trv, kb = sources.get("kyverno"), sources.get("trivy"), sources.get("kube-bench")
    trivy_workloads = _covered_workloads(trv)
    scores: list[ScoreResult] = []

    namespaced = [f for f in findings if f.resource.namespace]
    cluster_scoped = [f for f in findings if not f.resource.namespace]

    # 1. Phạm vi chính của scan
    if namespace:
        ns_findings = [f for f in namespaced if f.resource.namespace == namespace]
        scores.append(
            scorer.calculate(
                ns_findings,
                scan_id,
                namespace,
                scope=ScoreScope.NAMESPACE,
                sources={
                    "kyverno": _state(kyv),
                    "trivy": _state(trv, covered=any(w[0] == namespace for w in trivy_workloads)),
                },
            )
        )
    else:
        scores.append(
            scorer.calculate(
                findings,
                scan_id,
                None,
                scope=ScoreScope.CLUSTER,
                sources={"kyverno": _state(kyv), "trivy": _state(trv), "kube-bench": _state(kb)},
            )
        )

    # 2. Hạ tầng: kube-bench + ClusterPolicyReport, tách khỏi điểm workload
    scores.append(
        scorer.calculate(
            cluster_scoped,
            scan_id,
            None,
            scope=ScoreScope.INFRASTRUCTURE,
            sources={"kube-bench": _state(kb)},
        )
    )

    # 3. Từng workload
    by_workload: dict[WorkloadKey, list[UnifiedComplianceFinding]] = {}
    for f in namespaced:
        if f.workload_kind and f.workload_name:
            by_workload.setdefault((f.resource.namespace, f.workload_kind, f.workload_name), []).append(f)  # type: ignore[arg-type]
    workloads = set(by_workload) | trivy_workloads | _covered_workloads(kyv)
    if namespace:
        workloads = {w for w in workloads if w[0] == namespace}

    for ns, kind, name in sorted(workloads):
        scores.append(
            scorer.calculate(
                by_workload.get((ns, kind, name), []),
                scan_id,
                ns,
                scope=ScoreScope.WORKLOAD,
                workload=(kind, name),
                sources={
                    "kyverno": _state(kyv),
                    "trivy": _state(trv, covered=(ns, kind, name) in trivy_workloads),
                },
            )
        )

    return ScanScores(scores=scores, valid=scan_is_valid(sources, namespace))
