"""
Audit 5.2 — collector lỗi / CRD thiếu / không có report phải được báo ra,
không bị nuốt thành list rỗng.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from kubernetes_asyncio.client.exceptions import ApiException

from app.collector.aggregator import ComplianceAggregator
from app.collector.base import SourceStatus
from app.collector.kubebench import KubeBenchCollector
from app.collector.kyverno import KyvernoCollector
from app.collector.trivy import TrivyCollector


def _kyverno(mock_api):
    with patch("app.collector.kyverno.CustomObjectsApi", return_value=mock_api):
        return KyvernoCollector(MagicMock())


def _trivy(mock_api):
    with patch("app.collector.trivy.CustomObjectsApi", return_value=mock_api):
        return TrivyCollector(MagicMock())


def _kubebench(mock_core):
    with patch("app.collector.kubebench.CoreV1Api", return_value=mock_core):
        return KubeBenchCollector(MagicMock())


async def test_kyverno_api_error_is_error_not_empty():
    api = AsyncMock()
    api.list_namespaced_custom_object.side_effect = Exception("connection refused")
    api.list_cluster_custom_object.side_effect = Exception("connection refused")
    r = await _kyverno(api).collect_result("compliance-test")
    assert r.status == SourceStatus.ERROR
    assert "connection refused" in r.error
    assert r.findings == []


async def test_kyverno_raises_from_collect():
    """collect() không còn nuốt lỗi (trước đây trả [])."""
    api = AsyncMock()
    api.list_namespaced_custom_object.side_effect = Exception("boom")
    with pytest.raises(Exception, match="boom"):
        await _kyverno(api).collect("compliance-test")


async def test_trivy_crd_missing_is_error():
    """CRD chưa cài (scanner chưa deploy) → API 404 → error, không phải 0 CVE."""
    api = AsyncMock()
    api.list_namespaced_custom_object.side_effect = ApiException(status=404, reason="Not Found")
    r = await _trivy(api).collect_result("compliance-test")
    assert r.status == SourceStatus.ERROR
    assert "404" in r.error


async def test_kyverno_no_reports_is_empty(sample_policy_report):
    api = AsyncMock()
    api.list_namespaced_custom_object.return_value = {"items": []}
    api.list_cluster_custom_object.return_value = {"items": []}
    r = await _kyverno(api).collect_result("compliance-test")
    assert r.status == SourceStatus.EMPTY
    assert r.reports == 0


async def test_trivy_report_without_vulns_counts_as_coverage():
    report = {
        "metadata": {
            "name": "replicaset-b-app",
            "namespace": "compliance-test",
            "labels": {
                "trivy-operator.resource.kind": "ReplicaSet",
                "trivy-operator.resource.name": "workload-b-excellent-7f9b6c8d45",
                "trivy-operator.resource.namespace": "compliance-test",
                "trivy-operator.container.name": "app",
            },
        },
        "report": {"artifact": {"repository": "x", "tag": "1"}, "vulnerabilities": []},
    }
    api = AsyncMock()
    api.list_namespaced_custom_object.return_value = {"items": [report]}
    r = await _trivy(api).collect_result("compliance-test")
    assert r.status == SourceStatus.OK
    # Không có CVE nào, nhưng report sạch vẫn sinh đủ 3 check theo image (P2): đây là
    # bằng chứng PASS cho miền Supply Chain, khác với không có report (audit 5.2).
    assert [f.raw_data.get("check_level") for f in r.findings] == ["critical", "high", "medium"]
    assert all(f.raw_data["fixable_count"] == 0 for f in r.findings)
    assert ("compliance-test", "ReplicaSet", "workload-b-excellent-7f9b6c8d45") in r.covered


async def test_kubebench_placeholder_configmap_is_empty():
    """ConfigMap do GitOps tạo sẵn `{}` (CronJob chưa chạy) → empty."""
    core = AsyncMock()
    core.read_namespaced_config_map.return_value = MagicMock(data={"results.json": "{}"})
    r = await _kubebench(core).collect_result()
    assert r.status == SourceStatus.EMPTY


async def test_kubebench_configmap_not_found_is_error():
    core = AsyncMock()
    core.read_namespaced_config_map.side_effect = ApiException(status=404, reason="Not Found")
    r = await _kubebench(core).collect_result()
    assert r.status == SourceStatus.ERROR


async def test_kubebench_invalid_json_is_error():
    core = AsyncMock()
    core.read_namespaced_config_map.return_value = MagicMock(data={"results.json": "{not json"})
    r = await _kubebench(core).collect_result()
    assert r.status == SourceStatus.ERROR


async def test_aggregator_reports_per_source_status(tmp_path):
    """Fixture dir rỗng: cả 3 nguồn empty; aggregator vẫn trả trạng thái từng nguồn."""
    agg = ComplianceAggregator(None, fixtures_dir=str(tmp_path))
    result = await agg.collect_all()
    assert result.findings == []
    assert {k: v.status for k, v in result.sources.items()} == {
        "kyverno": SourceStatus.EMPTY,
        "trivy": SourceStatus.EMPTY,
        "kube-bench": SourceStatus.EMPTY,
    }


async def test_aggregator_keeps_going_when_one_source_fails(tmp_path):
    agg = ComplianceAggregator(None, fixtures_dir=str(tmp_path))
    agg.trivy._get_namespace_reports = AsyncMock(side_effect=RuntimeError("forbidden"))
    result = await agg.collect_all("compliance-test")
    assert result.sources["trivy"].status == SourceStatus.ERROR
    assert "forbidden" in result.sources["trivy"].error
    assert result.sources["kyverno"].status == SourceStatus.EMPTY
