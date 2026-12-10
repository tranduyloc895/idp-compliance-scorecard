"""
ComplianceScorer — Weighted scoring engine.

Algorithm:
  1. Group findings by ComplianceCategory
  0. Chỉ chấm và đếm finding_type = check. CVE (vulnerability) là chi tiết của
     check theo image của Trivy, không vào điểm (phương án P2, 2026-12-10).
  2. Per domain — trạng thái dữ liệu trước (audit 5.2):
     - error:          một nguồn bắt buộc lỗi khi thu thập
     - missing:        một nguồn bắt buộc không có dữ liệu cho phạm vi này
     - not_applicable: domain không có nguồn bắt buộc và không có finding
     - ok:             tính điểm
         base_score = (passed / total) * 100
         penalty    = Σ penalty[severity] cho mỗi FAIL CRITICAL/HIGH (cap)
         score      = clamp(base_score - penalty, 0, 100)
  3. overall_score = Σ(weight_i × score_i) / Σ weight_i trên các domain ok
     (None nếu không domain nào ok — thiếu dữ liệu KHÔNG phải 100 điểm)
  4. coverage = Σ weight domain ok / Σ weight domain áp dụng; valid = coverage == 1
  5. Classify → Excellent/Good/Fair/Poor (None khi không có điểm)
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import datetime
from typing import Optional

from app.models.finding import (
    ComplianceCategory,
    FindingStatus,
    FindingType,
    Severity,
    UnifiedComplianceFinding,
)
from app.models.score import DomainScore, DomainStatus, ScoreResult, ScoreScope, SourceState
from app.scorer.classifier import classify_score
from app.scorer.weights import (
    DOMAIN_WEIGHTS,
    MAX_DOMAIN_PENALTY,
    REQUIRED_SOURCES,
    SEVERITY_PENALTIES,
)

logger = logging.getLogger(__name__)


class ComplianceScorer:
    """
    Tính compliance score từ list of UnifiedComplianceFinding.

    Stateless — mỗi lần gọi calculate() tạo ScoreResult mới.
    """

    def calculate(
        self,
        findings: list[UnifiedComplianceFinding],
        scan_id: int,
        namespace: Optional[str] = None,
        *,
        scope: ScoreScope = ScoreScope.CLUSTER,
        workload: Optional[tuple[str, str]] = None,
        sources: Optional[dict[str, SourceState]] = None,
    ) -> ScoreResult:
        """
        Tính toán compliance score cho một phạm vi.

        Args:
            findings: Unified findings ĐÃ lọc theo phạm vi.
            scan_id: ID của scan hiện tại.
            namespace: Namespace của phạm vi (None = cluster-wide / infrastructure).
            scope: Đơn vị chấm điểm.
            workload: (kind, name) khi scope = workload.
            sources: Trạng thái các nguồn bắt buộc cho phạm vi này. None → suy
                từ findings: nguồn chỉ được coi là có dữ liệu khi có finding.
        """
        # P2: chỉ check được chấm/đếm; CVE là bằng chứng chi tiết của check theo image
        findings = [f for f in findings if f.finding_type == FindingType.CHECK]
        required = REQUIRED_SOURCES[scope]
        required_names = sorted(set().union(*required.values()))
        if sources is None:
            present = {f.source for f in findings}
            sources = {s: SourceState.OK if s in present else SourceState.MISSING for s in required_names}
        else:
            sources = {s: sources.get(s, SourceState.MISSING) for s in required_names}

        logger.info(
            "Calculating compliance score: %d findings, scope=%s namespace=%s workload=%s sources=%s",
            len(findings),
            scope.value,
            namespace or "-",
            "/".join(workload) if workload else "-",
            {k: v.value for k, v in sources.items()},
        )

        # 1. Group findings by category
        by_category: dict[ComplianceCategory, list[UnifiedComplianceFinding]] = defaultdict(list)
        for finding in findings:
            by_category[finding.category].append(finding)

        # 2. Per-domain status + score
        domain_scores = [
            self._calculate_domain_score(
                category, weight, by_category.get(category, []), required[category], sources
            )
            for category, weight in DOMAIN_WEIGHTS.items()
        ]

        # 3. Overall trên domain có dữ liệu; coverage trên domain áp dụng
        ok = [d for d in domain_scores if d.status == DomainStatus.OK]
        applicable = [d for d in domain_scores if d.status != DomainStatus.NOT_APPLICABLE]
        ok_weight = sum(d.weight for d in ok)
        applicable_weight = sum(d.weight for d in applicable)

        overall_score: Optional[float] = None
        if ok_weight > 0:
            overall = sum(d.score * d.weight for d in ok) / ok_weight  # type: ignore[operator]
            overall_score = round(min(max(overall, 0.0), 100.0), 2)
        coverage = round(ok_weight / applicable_weight, 4) if applicable_weight > 0 else 0.0
        valid = bool(applicable) and len(ok) == len(applicable)

        classification = classify_score(overall_score) if overall_score is not None else None

        # 4. Summary counters
        total_passed = sum(1 for f in findings if f.status == FindingStatus.PASS)
        total_failed = sum(1 for f in findings if f.status == FindingStatus.FAIL)
        critical_violations = sum(
            1 for f in findings if f.status == FindingStatus.FAIL and f.severity == Severity.CRITICAL
        )
        high_violations = sum(
            1 for f in findings if f.status == FindingStatus.FAIL and f.severity == Severity.HIGH
        )

        result = ScoreResult(
            scan_id=scan_id,
            overall_score=overall_score,
            classification=classification,
            domains=domain_scores,
            scanned_at=datetime.utcnow(),
            namespace=namespace,
            scope=scope,
            workload_kind=workload[0] if workload else None,
            workload_name=workload[1] if workload else None,
            coverage=coverage,
            valid=valid,
            sources=sources,
            source_counts=dict(Counter(f.source for f in findings)),
            total_findings=len(findings),
            total_passed=total_passed,
            total_failed=total_failed,
            critical_violations=critical_violations,
            high_violations=high_violations,
        )

        logger.info(
            "Score calculated: %s (%s) coverage=%.2f valid=%s | %d total, %d pass, %d fail",
            overall_score,
            classification.value if classification else "-",
            coverage,
            valid,
            len(findings),
            total_passed,
            total_failed,
        )
        return result

    def _domain_status(
        self,
        findings: list[UnifiedComplianceFinding],
        required: frozenset[str],
        sources: dict[str, SourceState],
    ) -> DomainStatus:
        if not required:
            return DomainStatus.OK if findings else DomainStatus.NOT_APPLICABLE
        states = {s: sources.get(s, SourceState.MISSING) for s in required}
        if SourceState.ERROR in states.values():
            return DomainStatus.ERROR
        if SourceState.MISSING in states.values():
            return DomainStatus.MISSING
        present = {f.source for f in findings}
        for s in required:
            # Mọi nguồn đều báo cả PASS lẫn FAIL (Trivy qua check theo image, kể cả
            # report 0 CVE): không có kết quả nào cho domain → check không chạy.
            if s not in present:
                return DomainStatus.MISSING
        return DomainStatus.OK

    def _calculate_domain_score(
        self,
        category: ComplianceCategory,
        weight: float,
        findings: list[UnifiedComplianceFinding],
        required: frozenset[str],
        sources: dict[str, SourceState],
    ) -> DomainScore:
        """
        Tính score cho 1 compliance domain.

        Công thức (khi status = ok), trên các check của domain:
          base = (passed / total) * 100
          penalty = Σ penalty[sev] for each FAIL with CRITICAL/HIGH
          score = clamp(base - penalty, 0, 100)
        """
        total = len(findings)
        passed = sum(1 for f in findings if f.status == FindingStatus.PASS)
        failed = sum(1 for f in findings if f.status == FindingStatus.FAIL)
        warned = sum(1 for f in findings if f.status == FindingStatus.WARN)

        def failed_with(sev: Severity) -> int:
            return sum(1 for f in findings if f.status == FindingStatus.FAIL and f.severity == sev)

        critical_count = failed_with(Severity.CRITICAL)
        high_count = failed_with(Severity.HIGH)

        status = self._domain_status(findings, required, sources)
        score: Optional[float] = None
        if status == DomainStatus.OK:
            base_score = (passed / total) * 100.0 if total else 100.0
            penalty = (
                critical_count * SEVERITY_PENALTIES[Severity.CRITICAL]
                + high_count * SEVERITY_PENALTIES[Severity.HIGH]
            )
            # Cap penalty để không kéo domain về 0 quá dễ
            penalty = min(penalty, MAX_DOMAIN_PENALTY)
            score = round(max(0.0, min(100.0, base_score - penalty)), 2)

        return DomainScore(
            domain=category,
            status=status,
            score=score,
            weight=weight,
            total_checks=total,
            passed=passed,
            failed=failed,
            warned=warned,
            critical_count=critical_count,
            high_count=high_count,
            medium_count=failed_with(Severity.MEDIUM),
            low_count=failed_with(Severity.LOW),
        )
