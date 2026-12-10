"""
Collector thử lại khi API server trả 429/503 (lab 2026-12-07, scan 4).

API server EKS trả 429 "storage is (re)initializing" với Retry-After: 1 khi
Kyverno đọc ClusterPolicyReport. Collector bỏ cuộc và cả scan bị ghi
valid=false. Giờ: thử lại có giới hạn, tôn trọng Retry-After; hết lượt thì vẫn
là error (audit 5.2), không bao giờ thành "0 finding".
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from kubernetes_asyncio.client.exceptions import ApiException

from app.collector import base
from app.collector.base import BaseCollector, SourceStatus, retry_delay
from app.collector.kyverno import KyvernoCollector
from app.collector.trivy import TrivyCollector

CLEAN_REPORT = {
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


def api_error(status: int, retry_after: str | None = None) -> ApiException:
    e = ApiException(status=status, reason="error")
    if retry_after is not None:
        e.headers = {"Retry-After": retry_after}
    return e


@pytest.fixture
def sleeps(monkeypatch):
    """Thay asyncio.sleep: ghi lại thời gian chờ, không chờ thật."""
    calls: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        calls.append(seconds)

    monkeypatch.setattr(BaseCollector, "_sleep", staticmethod(fake_sleep))
    return calls


def _trivy(mock_api):
    with patch("app.collector.trivy.CustomObjectsApi", return_value=mock_api):
        return TrivyCollector(MagicMock())


def _kyverno(mock_api):
    with patch("app.collector.kyverno.CustomObjectsApi", return_value=mock_api):
        return KyvernoCollector(MagicMock())


async def test_429_then_success_is_ok(sleeps):
    api = AsyncMock()
    api.list_namespaced_custom_object.side_effect = [api_error(429, "1"), {"items": [CLEAN_REPORT]}]
    r = await _trivy(api).collect_result("compliance-test")
    assert r.status == SourceStatus.OK
    assert r.attempts == 2
    assert sleeps == [1.0]  # theo Retry-After
    assert r.summary()["attempts"] == 2
    assert len(r.findings) == 3  # 3 check theo image của report sạch


async def test_lab_case_kyverno_cluster_reports_429_once(sleeps):
    """Đúng tình huống lab: ClusterPolicyReport trả 429 một lần, PolicyReport bình thường."""
    api = AsyncMock()
    api.list_namespaced_custom_object.return_value = {"items": []}
    api.list_cluster_custom_object.side_effect = [api_error(429, "1"), {"items": []}]
    r = await _kyverno(api).collect_result("compliance-test")
    assert r.status != SourceStatus.ERROR
    assert r.attempts == 2
    assert sleeps == [1.0]


async def test_503_until_attempts_exhausted_is_error(sleeps):
    """Hết lượt thử: giữ hành vi cũ (error, scan không hợp lệ), không thành 0 finding."""
    api = AsyncMock()
    api.list_namespaced_custom_object.side_effect = api_error(503)
    r = await _trivy(api).collect_result("compliance-test")
    assert r.status == SourceStatus.ERROR
    assert r.findings == []
    assert r.attempts == base.MAX_ATTEMPTS == 4
    assert api.list_namespaced_custom_object.await_count == 4
    assert sleeps == [1.0, 2.0, 4.0]  # không có Retry-After: backoff 1, 2, 4 s
    assert "after 4 attempts" in r.error and "503" in r.error


@pytest.mark.parametrize("status", [400, 401, 403, 404, 500])
async def test_other_api_errors_are_not_retried(sleeps, status):
    api = AsyncMock()
    api.list_namespaced_custom_object.side_effect = api_error(status)
    r = await _trivy(api).collect_result("compliance-test")
    assert r.status == SourceStatus.ERROR
    assert r.attempts == 1
    assert api.list_namespaced_custom_object.await_count == 1
    assert sleeps == []


async def test_non_api_errors_are_not_retried(sleeps):
    api = AsyncMock()
    api.list_namespaced_custom_object.side_effect = ConnectionError("connection refused")
    r = await _trivy(api).collect_result("compliance-test")
    assert r.status == SourceStatus.ERROR
    assert r.attempts == 1
    assert sleeps == []


def test_retry_delay_rules():
    # Retry-After được tôn trọng, nhưng có trần
    assert retry_delay(api_error(429, "3"), 1) == 3.0
    assert retry_delay(api_error(429, "120"), 1) == base.MAX_RETRY_DELAY_SECONDS
    # Retry-After dạng HTTP-date hoặc thiếu → backoff 1, 2, 4
    assert retry_delay(api_error(503, "Wed, 21 Oct 2026 07:28:00 GMT"), 1) == 1.0
    assert retry_delay(api_error(503), 2) == 2.0
    assert retry_delay(api_error(503), 3) == 4.0
    # Hết lượt thử
    assert retry_delay(api_error(429, "1"), base.MAX_ATTEMPTS) is None
    # Không phải lỗi tạm thời
    assert retry_delay(api_error(404), 1) is None
    assert retry_delay(ValueError("bad json"), 1) is None
