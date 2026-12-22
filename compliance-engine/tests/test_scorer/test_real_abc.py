"""
Phương án P2 chấm Supply Chain trên finding THẬT của A/B/C (lab EKS 2026-12-07).

Fixture: tests/fixtures/real_abc_20261207 (xem README ở đó; file Trivy của B bị
cắt ở 200/279 finding). Finding Trivy được dựng lại thành VulnerabilityReport và
chạy qua collector → normalizer → scorer thật, không tính tay.

Ngưỡng đã chốt (2026-12-10): A < 60 (Poor), B ≥ 90 (Excellent), A < C < B.
B "excellent" dùng image hiện hành, tự build trong CI (gate CRITICAL/HIGH); image cũ 1.27.0 có 14 CVE Critical có bản
sửa nên không thể là Excellent dưới bất kỳ công thức trung thực nào.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.collector.base import SourceStatus
from app.collector.fixtures import FixtureTrivyCollector
from app.models.finding import (
    ComplianceCategory,
    FindingStatus,
    FindingType,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.models.score import ScoreScope, SourceState
from app.normalizer.mapper import NormalizerMapper, merge_duplicates
from app.scorer.engine import ComplianceScorer

FIXTURE = Path(__file__).parents[1] / "fixtures" / "real_abc_20261207"
NS = "compliance-test"
SC = ComplianceCategory.SUPPLY_CHAIN

_PKG = re.compile(r"\[Package: (\S+) (\S+)→fix: ([^\]]+)\]")
_IMG = re.compile(r"\[Image: ([^\]]+)\]")


def _load(workload: str, source: str) -> list[dict]:
    path = FIXTURE / f"findings-workload-{workload}-{source}.json"
    return json.loads(path.read_text(encoding="utf-8"))["data"]["findings"]


def _kyverno(workload: str) -> list[UnifiedComplianceFinding]:
    return [
        UnifiedComplianceFinding(
            finding_id=d["finding_id"],
            source="kyverno",
            category=ComplianceCategory(d["category"]),
            severity=Severity(d["severity"]),
            status=FindingStatus(d["status"]),
            resource=K8sResource(kind=d["resource_kind"], name=d["resource_name"], namespace=d["resource_namespace"]),
            title=d["title"],
            description=d["description"] or "",
            workload_kind=d["workload_kind"],
            workload_name=d["workload_name"],
        )
        for d in _load(workload, "kyverno")
    ]


def _report(workload: str, cves: list[dict] | None = None, image: str | None = None) -> dict:
    """VulnerabilityReport dựng lại từ finding Trivy đã chuẩn hoá (cves=None → đọc fixture)."""
    rows = _load(workload, "trivy") if cves is None else cves
    vulns = []
    for d in rows:
        pkg = _PKG.search(d["description"])
        image = image or _IMG.search(d["description"]).group(1)
        fixed = pkg.group(3)
        vulns.append(
            {
                # finding_id = TRV-<vuln id>-<hash 8>
                "vulnerabilityID": d["finding_id"][len("TRV-") : -len("-12345678")],
                "resource": pkg.group(1),
                "installedVersion": pkg.group(2),
                "fixedVersion": "" if fixed == "no fix available" else fixed,
                # Trivy UNKNOWN được normalizer đưa về info
                "severity": "UNKNOWN" if d["severity"] == "info" else d["severity"].upper(),
                "title": d["title"],
            }
        )
    name = rows[0]["resource_name"] if rows else f"workload-{workload}-5d4f8b7c9d"
    repo, _, tag = (image or "unknown:unknown").rpartition(":")
    return {
        "metadata": {
            "name": f"replicaset-{name}-app",
            "namespace": NS,
            "labels": {
                "trivy-operator.resource.kind": "ReplicaSet",
                "trivy-operator.resource.name": name,
                "trivy-operator.resource.namespace": NS,
                "trivy-operator.container.name": "app",
            },
        },
        "report": {"artifact": {"repository": repo, "tag": tag}, "vulnerabilities": vulns},
    }


async def _score(workload: str, report: dict, tmp_path: Path):
    (tmp_path / "vulnerabilityreports.json").write_text(json.dumps({"items": [report]}), encoding="utf-8")
    trivy = await FixtureTrivyCollector(tmp_path).collect_result(NS)
    assert trivy.status == SourceStatus.OK
    unified = merge_duplicates(NormalizerMapper().normalize_all(trivy.findings) + _kyverno(workload))
    result = ComplianceScorer().calculate(
        unified,
        scan_id=1,
        namespace=NS,
        scope=ScoreScope.WORKLOAD,
        workload=("Deployment", f"workload-{workload}"),
        sources={"kyverno": SourceState.OK, "trivy": SourceState.OK},
    )
    assert result.valid
    return result, unified


def _checks(unified) -> dict[str, str]:
    return {
        f.severity.value: f.status.value
        for f in unified
        if f.source == "trivy" and f.finding_type == FindingType.CHECK
    }


async def test_workload_a_real(tmp_path):
    """
    Snapshot API 2026-12-07 không lưu trường `score` (CVSS): 26 CVE `UNKNOWN`
    thiếu `score` nên giữ nguyên `info` (3 check Trivy PASS; `:latest` FAIL → SC 75).
    """
    r, unified = await _score("a-poor", _report("a-poor"), tmp_path)
    assert _checks(unified) == {"critical": "pass", "high": "pass", "medium": "pass"}
    assert sum(f.finding_type == FindingType.VULNERABILITY for f in unified) == 26
    sc = r.get_domain(SC)
    # Kyverno disallow-latest-tag 1 PASS + 1 FAIL(high), 3 check PASS: 4/5 - 5
    assert (sc.total_checks, sc.passed, sc.score) == (5, 4, 75.0)
    assert r.overall_score == 31.15
    assert r.classification.value == "poor"
    assert r.total_findings == 12  # 9 Kyverno + 3 check; CVE không được đếm


# 7 CVE (13 finding) của `nginx:latest` ở lab 2026-12-10.
# LƯU Ý: trường `score` (CVSS v3) dưới đây lấy từ Trivy CLI chạy trong CI
# (workflow diag-trivy-severity ngày 2026-12-15), KHÔNG phải chụp từ
# VulnerabilityReport CRD trên cluster thật (chưa có bằng chứng trực tiếp
# trường `score` trong CRD; sẽ kiểm trên EKS ở lab 6).
_A_20261210_UNKNOWN_WITH_CVSS: list[dict] = [
    {"vulnerabilityID": "CVE-2026-124851", "resource": "libzstd1", "installedVersion": "1.5.7+dfsg-1", "fixedVersion": "1.5.7+dfsg-1+deb13u1", "severity": "UNKNOWN", "score": 7.5},
    {"vulnerabilityID": "CVE-2026-136270", "resource": "libc-bin", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 7.8},
    {"vulnerabilityID": "CVE-2026-136270", "resource": "libc6", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 7.8},
    {"vulnerabilityID": "CVE-2026-84243", "resource": "libc-bin", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 7.0},
    {"vulnerabilityID": "CVE-2026-84243", "resource": "libc6", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 7.0},
    {"vulnerabilityID": "CVE-2026-115819", "resource": "libc-bin", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 4.8},
    {"vulnerabilityID": "CVE-2026-115819", "resource": "libc6", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 4.8},
    {"vulnerabilityID": "CVE-2026-121757", "resource": "libc-bin", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 5.9},
    {"vulnerabilityID": "CVE-2026-121757", "resource": "libc6", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 5.9},
    {"vulnerabilityID": "CVE-2026-121758", "resource": "libc-bin", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 5.9},
    {"vulnerabilityID": "CVE-2026-121758", "resource": "libc6", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 5.9},
    {"vulnerabilityID": "CVE-2026-124024", "resource": "libc-bin", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 5.9},
    {"vulnerabilityID": "CVE-2026-124024", "resource": "libc6", "installedVersion": "2.41-12+deb13u5", "fixedVersion": "2.41-12+deb13u6", "severity": "UNKNOWN", "score": 5.9},
]


async def test_abc_scores_with_cvss_fallback(tmp_path):
    """
    Q1(c): khi VulnerabilityReport có `score` (CVSS v3) trên các CVE `UNKNOWN`,
    collector suy lại High/Medium cho A → A = 17.31 (SC 30), B = 100, C = 40.64.
    """
    a_rep = _report("a-poor", cves=[], image="library/nginx:latest")
    a_rep["report"]["vulnerabilities"] = [dict(v) for v in _A_20261210_UNKNOWN_WITH_CVSS]

    c_rep = _report("c-fair")
    for v in c_rep["report"]["vulnerabilities"]:
        if v["severity"] == "UNKNOWN":
            # Giá trị giả định (synthetic) để kiểm fallback trên CVE UNKNOWN của C
            # không làm sai lệch kết quả (C vốn đã FAIL cả 3 mức từ các CVE có severity sẵn).
            v["score"] = 6.5

    b_rep = _report("b-excellent", cves=[], image="retail-store/workload-b-excellent:ci")

    a, a_unified = await _score("a-poor", a_rep, tmp_path)
    b, _ = await _score("b-excellent", b_rep, tmp_path)
    c, _ = await _score("c-fair", c_rep, tmp_path)

    assert _checks(a_unified) == {"critical": "pass", "high": "fail", "medium": "fail"}
    for f in a_unified:
        if f.source == "trivy" and f.finding_type == FindingType.VULNERABILITY:
            assert f.raw_metadata is not None
            assert f.raw_metadata["severity_source"] == "cvss_fallback"

    assert (a.get_domain(SC).score, a.overall_score, a.classification.value) == (30.0, 17.31, "poor")
    assert (b.get_domain(SC).score, b.overall_score, b.classification.value) == (100.0, 100.0, "excellent")
    assert (c.get_domain(SC).score, c.overall_score, c.classification.value) == (20.0, 40.64, "poor")
    assert a.overall_score < 60 and b.overall_score >= 90
    assert a.overall_score < c.overall_score < b.overall_score


async def test_workload_c_real(tmp_path):
    """nginx-unprivileged:1.24.0: 9 Critical, 59 High, 29 Medium có bản sửa → 3 check FAIL."""
    r, unified = await _score("c-fair", _report("c-fair"), tmp_path)
    assert _checks(unified) == {"critical": "fail", "high": "fail", "medium": "fail"}
    sc = r.get_domain(SC)
    # 2 PASS / 5 = 40, trừ 15 (check Critical) + 5 (check High) = 20
    assert (sc.total_checks, sc.passed, sc.score) == (5, 2, 20.0)
    assert (sc.critical_count, sc.high_count, sc.medium_count) == (1, 1, 1)
    assert r.overall_score == 40.64
    assert r.classification.value == "poor"


async def test_workload_b_old_image_is_not_excellent(tmp_path):
    """
    Image cũ 1.27.0 (14 Critical, 57 High có bản sửa) không thể Excellent.

    Fixture thiếu 44 CVE Medium (bị cắt ở limit=200) nên check MEDIUM PASS:
    SC = 3/5 - 20 = 40, B = 81.54. Trên cluster thật (check MEDIUM FAIL):
    SC = 2/5 - 20 = 20, B = 75.38. Cả hai đều Good.
    """
    r, unified = await _score("b-excellent", _report("b-excellent"), tmp_path)
    assert _checks(unified) == {"critical": "fail", "high": "fail", "medium": "pass"}
    assert r.get_domain(SC).score == 40.0
    assert r.overall_score == 81.54
    assert r.classification.value == "good"


async def test_workload_b_current_image_clean(tmp_path):
    """
    B với image tự build (image/Dockerfile: nginx:1.30.9-alpine-slim + apk upgrade),
    giả định report 0 CVE C/H/M có bản sửa (kiểm ở lab).

    CI ci-workload-b.yml chặn push khi còn CVE CRITICAL/HIGH có bản sửa, nên trên
    cluster chỉ còn hai khả năng: 0 Medium → 100 (test này), hoặc có Medium → 93.85
    (test kế tiếp). Cả hai đều ≥ 90. Kyverno của B giữ nguyên dữ liệu thật (9/9 PASS).
    """
    report = _report("b-excellent", cves=[], image="retail-store/workload-b-excellent:ci")
    r, unified = await _score("b-excellent", report, tmp_path)
    assert _checks(unified) == {"critical": "pass", "high": "pass", "medium": "pass"}
    assert r.get_domain(SC).score == 100.0
    assert r.overall_score == 100.0
    assert r.classification.value == "excellent"


async def test_b_with_a_few_medium_cves_stays_excellent(tmp_path):
    """Image trôi theo thời gian (A: 1 → 26 CVE trong 3 ngày). Vài CVE Medium mới không kéo B khỏi Excellent."""
    c_medium = [d for d in _load("c-fair", "trivy") if d["severity"] == "medium"][:3]
    r, _ = await _score("b-excellent", _report("b-excellent", cves=c_medium), tmp_path)
    assert r.get_domain(SC).score == 80.0  # 4/5, check Medium không có penalty
    assert r.overall_score == 93.85
    assert r.classification.value == "excellent"


@pytest.mark.parametrize("b_report", ["clean", "old"])
async def test_thresholds_and_ranking(tmp_path, b_report):
    """Ngưỡng đã chốt: A < 60, B ≥ 90 (image hiện hành), A < C < B. Image cũ của B vẫn xếp trên C."""
    a, _ = await _score("a-poor", _report("a-poor"), tmp_path)
    c, _ = await _score("c-fair", _report("c-fair"), tmp_path)
    if b_report == "clean":
        b, _ = await _score("b-excellent", _report("b-excellent", cves=[], image="x:1"), tmp_path)
        assert b.overall_score >= 90
    else:
        b, _ = await _score("b-excellent", _report("b-excellent"), tmp_path)
    assert a.overall_score < 60
    assert a.overall_score < c.overall_score < b.overall_score
