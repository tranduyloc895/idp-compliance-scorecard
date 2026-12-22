"""
Tests cho raw_metadata persistence, enrich_workload_metadata và Findings API metadata.
"""

from __future__ import annotations

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_cache, get_db
from app.api.routes.findings import router as findings_router
from app.models.finding import (
    ComplianceCategory,
    FindingRecord,
    FindingStatus,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.normalizer.mapper import enrich_workload_metadata


def test_finding_record_round_trips_raw_metadata():
    meta = {
        "check_level": "high",
        "severity_source": "cvss_fallback",
        "cvss_fallback_count": 3,
        "container_name": "app",
        "image": "library/nginx:latest",
    }
    record = FindingRecord(
        id=42,
        scan_id=5,
        finding_id="TRV-IMG-HIGH-abc12345",
        source="trivy",
        category="supply_chain",
        severity="high",
        status="fail",
        finding_type="check",
        resource_kind="ReplicaSet",
        resource_name="workload-a-poor-6d8c9f7b5d",
        resource_namespace="compliance-test",
        workload_kind="Deployment",
        workload_name="workload-a-poor",
        title="Image has no fixable HIGH vulnerabilities",
        description="3 fixable HIGH CVE(s) in image library/nginx:latest (container app)",
        raw_metadata=meta,
        collected_at=datetime(2026, 12, 15, 8, 0, 0),
    )

    unified = record.to_unified()
    assert unified.raw_metadata == meta
    assert unified.raw_metadata["severity_source"] == "cvss_fallback"
    assert unified.raw_metadata["container_name"] == "app"


def test_enrich_workload_metadata_propagates_container_and_image_within_same_workload():
    kyv_a = UnifiedComplianceFinding(
        finding_id="KYV-disallow-latest-tag-11111111",
        source="kyverno",
        category=ComplianceCategory.SUPPLY_CHAIN,
        severity=Severity.HIGH,
        status=FindingStatus.FAIL,
        resource=K8sResource(kind="Deployment", name="workload-a-poor", namespace="compliance-test"),
        workload_kind="Deployment",
        workload_name="workload-a-poor",
        title="Policy violation: disallow-latest-tag",
        description="latest tag not allowed",
        raw_metadata={"policy": "disallow-latest-tag"},
    )
    trv_a = UnifiedComplianceFinding(
        finding_id="TRV-IMG-HIGH-22222222",
        source="trivy",
        category=ComplianceCategory.SUPPLY_CHAIN,
        severity=Severity.HIGH,
        status=FindingStatus.FAIL,
        resource=K8sResource(kind="ReplicaSet", name="workload-a-poor-abcdef1234", namespace="compliance-test"),
        workload_kind="Deployment",
        workload_name="workload-a-poor",
        title="Image has no fixable HIGH vulnerabilities",
        description="1 fixable HIGH CVE",
        raw_metadata={"container_name": "app", "image": "library/nginx:latest", "severity_source": "cvss_fallback"},
    )
    kyv_other = UnifiedComplianceFinding(
        finding_id="KYV-require-labels-33333333",
        source="kyverno",
        category=ComplianceCategory.PLATFORM_CONFIG,
        severity=Severity.LOW,
        status=FindingStatus.FAIL,
        resource=K8sResource(kind="Deployment", name="other-app", namespace="default"),
        workload_kind="Deployment",
        workload_name="other-app",
        title="Policy violation: require-labels",
        description="missing labels",
        raw_metadata={"policy": "require-labels"},
    )

    enriched = enrich_workload_metadata([kyv_a, trv_a, kyv_other])
    assert enriched[0].raw_metadata["container_name"] == "app"
    assert enriched[0].raw_metadata["image"] == "library/nginx:latest"
    assert enriched[0].raw_metadata["policy"] == "disallow-latest-tag"
    # Workload khác không bị ghi nhầm metadata
    assert "container_name" not in enriched[2].raw_metadata
    assert "image" not in enriched[2].raw_metadata


def test_findings_api_exposes_severity_source_and_public_metadata():
    rec = FindingRecord(
        id=101,
        scan_id=7,
        finding_id="TRV-IMG-HIGH-99999999",
        source="trivy",
        category="supply_chain",
        severity="high",
        status="fail",
        finding_type="check",
        resource_kind="ReplicaSet",
        resource_name="workload-a-poor-6d8c9f7b5d",
        resource_namespace="compliance-test",
        workload_kind="Deployment",
        workload_name="workload-a-poor",
        title="Image has no fixable HIGH vulnerabilities",
        description="3 fixable HIGH CVE(s)",
        raw_metadata={
            "check_level": "high",
            "fixable_count": 3,
            "severity_source": "cvss_fallback",
            "cvss_fallback_count": 3,
            "container_name": "app",
            "image": "library/nginx:latest",
            "internal_debug_blob": "should-not-leak",
        },
        collected_at=datetime(2026, 12, 15, 8, 0, 0),
    )

    list_result = MagicMock()
    list_result.scalars.return_value.all.return_value = [rec]
    count_result = MagicMock()
    count_result.scalar_one.return_value = 1
    single_result = MagicMock()
    single_result.scalar_one_or_none.return_value = rec

    db = AsyncMock()
    db.execute = AsyncMock(side_effect=[list_result, count_result, single_result])

    cache = AsyncMock()
    cache.get_findings = AsyncMock(return_value=None)
    cache.set_findings = AsyncMock()

    async def _override_db():
        yield db

    app = FastAPI()
    app.include_router(findings_router, prefix="/api/v1")
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_cache] = lambda: cache

    with TestClient(app) as client:
        r_list = client.get("/api/v1/findings")
        assert r_list.status_code == 200
        item = r_list.json()["data"]["findings"][0]
        assert item["severity_source"] == "cvss_fallback"
        assert item["metadata"]["container_name"] == "app"
        assert item["metadata"]["image"] == "library/nginx:latest"
        assert item["metadata"]["cvss_fallback_count"] == 3
        assert "internal_debug_blob" not in item["metadata"]

        r_one = client.get("/api/v1/findings/101")
        assert r_one.status_code == 200
        detail = r_one.json()
        assert detail["severity_source"] == "cvss_fallback"
        assert detail["metadata"]["check_level"] == "high"
        assert "internal_debug_blob" not in detail["metadata"]
