"""
Tests cho CVSS v3 severity fallback trong TrivyCollector (buổi 6 Q1c).

Khắc phục bug upstream `trivy-operator` `pkg/vulnerabilityreport/io.go#L154`
(#3022, #3147): khi `SeveritySource` rỗng, operator ghi `severity: UNKNOWN`
nhưng vẫn điền `score` (CVSS v3).
"""

from __future__ import annotations

import logging

import pytest

from app.collector.trivy import (
    SEVERITY_SOURCE_CVSS_FALLBACK,
    SEVERITY_SOURCE_TRIVY,
    TrivyCollector,
    resolve_trivy_severity,
)


def _collector() -> TrivyCollector:
    return TrivyCollector.__new__(TrivyCollector)


def _report(vulns: list[dict]) -> dict:
    return {
        "metadata": {
            "name": "replicaset-web-5d4f8b7c9d-app",
            "namespace": "compliance-test",
            "labels": {
                "trivy-operator.resource.kind": "ReplicaSet",
                "trivy-operator.resource.name": "web-5d4f8b7c9d",
                "trivy-operator.resource.namespace": "compliance-test",
                "trivy-operator.container.name": "app",
            },
        },
        "report": {
            "artifact": {"repository": "library/nginx", "tag": "latest"},
            "vulnerabilities": vulns,
        },
    }


@pytest.mark.parametrize(
    ("score", "expected_severity"),
    [
        (10.0, "critical"),
        (9.0, "critical"),
        (8.9, "high"),
        (7.0, "high"),
        (6.9, "medium"),
        (4.0, "medium"),
        (3.9, "low"),
        (0.1, "low"),
    ],
)
def test_cvss_thresholds_on_unknown(score: float, expected_severity: str):
    sev, src = resolve_trivy_severity("UNKNOWN", score)
    assert sev == expected_severity
    assert src == SEVERITY_SOURCE_CVSS_FALLBACK


@pytest.mark.parametrize(
    "empty_or_zero_score",
    [None, "", 0, 0.0, -1.5, "not-a-number", False, True, float("nan")],
)
def test_unknown_with_missing_or_zero_score_stays_unknown(empty_or_zero_score):
    sev, src = resolve_trivy_severity("UNKNOWN", empty_or_zero_score)
    assert sev == "unknown"
    assert src == SEVERITY_SOURCE_TRIVY


@pytest.mark.parametrize(
    ("existing_severity", "score", "expected"),
    [
        # Không ghi đè mức Trivy đã có, kể cả khi CVSS lệch mức vendor
        ("MEDIUM", 7.0, "medium"),
        ("LOW", 9.8, "low"),
        ("HIGH", 4.2, "high"),
        ("CRITICAL", 0.0, "critical"),
        ("HIGH", None, "high"),
        ("medium", "", "medium"),
    ],
)
def test_does_not_overwrite_existing_trivy_severity(existing_severity: str, score, expected: str):
    sev, src = resolve_trivy_severity(existing_severity, score)
    assert sev == expected
    assert src == SEVERITY_SOURCE_TRIVY


def test_extract_and_image_checks_record_severity_source(caplog: pytest.LogCaptureFixture):
    rep = _report(
        [
            {
                "vulnerabilityID": "CVE-2026-0001",
                "resource": "openssl",
                "installedVersion": "3.0.0",
                "fixedVersion": "3.0.1",
                "severity": "CRITICAL",
                "score": 9.8,
            },
            {
                "vulnerabilityID": "CVE-2026-124851",
                "resource": "libzstd1",
                "installedVersion": "1.5.7",
                "fixedVersion": "1.5.7+deb13u1",
                "severity": "UNKNOWN",
                "score": 7.5,
            },
            {
                "vulnerabilityID": "CVE-2026-115819",
                "resource": "libc6",
                "installedVersion": "2.41",
                "fixedVersion": "2.41+deb13u6",
                "severity": "UNKNOWN",
                "score": 4.8,
            },
        ]
    )
    collector = _collector()
    with caplog.at_level(logging.WARNING, logger="app.collector.trivy"):
        vulns = collector._extract_vulnerabilities(rep)
        checks = collector._image_checks(rep)

    assert caplog.records == []
    by_id = {f.raw_data["vulnerability_id"]: f.raw_data for f in vulns}
    assert (by_id["CVE-2026-0001"]["severity"], by_id["CVE-2026-0001"]["severity_source"]) == (
        "critical",
        SEVERITY_SOURCE_TRIVY,
    )
    assert (by_id["CVE-2026-124851"]["severity"], by_id["CVE-2026-124851"]["severity_source"]) == (
        "high",
        SEVERITY_SOURCE_CVSS_FALLBACK,
    )
    assert (by_id["CVE-2026-115819"]["severity"], by_id["CVE-2026-115819"]["severity_source"]) == (
        "medium",
        SEVERITY_SOURCE_CVSS_FALLBACK,
    )

    checks_by_level = {c.raw_data["check_level"]: c.raw_data for c in checks}
    assert checks_by_level["critical"]["fixable_count"] == 1
    assert checks_by_level["critical"]["severity_source"] == SEVERITY_SOURCE_TRIVY
    assert checks_by_level["critical"]["cvss_fallback_count"] == 0

    assert checks_by_level["high"]["fixable_count"] == 1
    assert checks_by_level["high"]["severity_source"] == SEVERITY_SOURCE_CVSS_FALLBACK
    assert checks_by_level["high"]["cvss_fallback_count"] == 1

    assert checks_by_level["medium"]["fixable_count"] == 1
    assert checks_by_level["medium"]["severity_source"] == SEVERITY_SOURCE_CVSS_FALLBACK
    assert checks_by_level["medium"]["cvss_fallback_count"] == 1


def test_fixable_unknown_without_score_stays_unknown_and_logs_warning(
    caplog: pytest.LogCaptureFixture,
):
    rep = _report(
        [
            {
                "vulnerabilityID": "CVE-2026-9001",
                "resource": "libc6",
                "installedVersion": "2.41",
                "fixedVersion": "2.41+fix",
                "severity": "UNKNOWN",
                "score": 0.0,
            },
            {
                "vulnerabilityID": "CVE-2026-9002",
                "resource": "libc-bin",
                "installedVersion": "2.41",
                "fixedVersion": "2.41+fix",
                "severity": "UNKNOWN",
            },
            {
                # Chưa có bản sửa -> không cảnh báo fixable UNKNOWN
                "vulnerabilityID": "CVE-2026-9003",
                "resource": "zlib",
                "installedVersion": "1.2",
                "fixedVersion": "",
                "severity": "UNKNOWN",
            },
        ]
    )
    collector = _collector()
    with caplog.at_level(logging.WARNING, logger="app.collector.trivy"):
        vulns = collector._extract_vulnerabilities(rep)
        checks = collector._image_checks(rep)

    for v in vulns:
        assert v.raw_data["severity"] == "unknown"
        assert v.raw_data["severity_source"] == SEVERITY_SOURCE_TRIVY

    for c in checks:
        assert c.raw_data["fixable_count"] == 0
        assert c.raw_data["unscored_fixable_unknown_count"] == 2

    assert len(caplog.records) == 1
    msg = caplog.records[0].getMessage()
    assert "2 fixable UNKNOWN" in msg
    assert "CVE-2026-9001" in msg and "CVE-2026-9002" in msg
    assert "CVE-2026-9003" not in msg
