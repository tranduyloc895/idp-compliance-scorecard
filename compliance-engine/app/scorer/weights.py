"""
Scoring weights và penalty configuration.

Tách ra file riêng để dễ điều chỉnh không cần sửa logic engine.
Thay đổi weights ảnh hưởng trực tiếp đến overall score calculation.
"""

from app.models.finding import ComplianceCategory, Severity
from app.models.score import ScoreScope

# ---------------------------------------------------------------------------
# Domain weights — phải sum = 1.0
# ---------------------------------------------------------------------------
DOMAIN_WEIGHTS: dict[ComplianceCategory, float] = {
    ComplianceCategory.CLUSTER_SECURITY: 0.35,   # CIS control plane / etcd / network
    ComplianceCategory.WORKLOAD_SECURITY: 0.35,  # Pod security / RBAC
    ComplianceCategory.SUPPLY_CHAIN: 0.20,        # Image CVEs / tag policy
    ComplianceCategory.PLATFORM_CONFIG: 0.10,    # Labels / limits / probes
}

# Validation: đảm bảo weights sum = 1.0
_weight_sum = sum(DOMAIN_WEIGHTS.values())
assert abs(_weight_sum - 1.0) < 1e-9, f"Domain weights must sum to 1.0, got {_weight_sum}"

# ---------------------------------------------------------------------------
# Severity penalties — điểm trừ cho mỗi FAIL finding theo severity
# ---------------------------------------------------------------------------
# NOTE: Penalties áp dụng PER FINDING (không phải per category)
# Cap: score không xuống dưới 0
SEVERITY_PENALTIES: dict[Severity, float] = {
    Severity.CRITICAL: 15.0,  # -15 per CRITICAL FAIL
    Severity.HIGH: 5.0,       # -5 per HIGH FAIL
    Severity.MEDIUM: 0.0,     # Không penalty (tính qua pass rate)
    Severity.LOW: 0.0,
    Severity.INFO: 0.0,
}

# Maximum penalty cap cho 1 domain (để tránh 1 domain kéo overall về 0)
MAX_DOMAIN_PENALTY: float = 50.0

# ---------------------------------------------------------------------------
# Nguồn bắt buộc cho từng domain theo phạm vi chấm điểm (audit 5.2 / 5.3)
# ---------------------------------------------------------------------------
# Domain chỉ có điểm khi MỌI nguồn bắt buộc có dữ liệu cho phạm vi đó.
# Domain không có nguồn bắt buộc: chấm nếu có finding (nguồn phụ, ví dụ
# kube-bench section 4/5 hoặc ClusterPolicyReport), ngược lại not_applicable.
_CS = ComplianceCategory.CLUSTER_SECURITY
_WS = ComplianceCategory.WORKLOAD_SECURITY
_SC = ComplianceCategory.SUPPLY_CHAIN
_PC = ComplianceCategory.PLATFORM_CONFIG

_WORKLOAD_SOURCES: dict[ComplianceCategory, frozenset[str]] = {
    _CS: frozenset(),
    _WS: frozenset({"kyverno"}),
    _SC: frozenset({"kyverno", "trivy"}),  # disallow-latest-tag + check theo image
    _PC: frozenset({"kyverno"}),
}

REQUIRED_SOURCES: dict[ScoreScope, dict[ComplianceCategory, frozenset[str]]] = {
    ScoreScope.CLUSTER: {**_WORKLOAD_SOURCES, _CS: frozenset({"kube-bench"})},
    ScoreScope.NAMESPACE: _WORKLOAD_SOURCES,
    ScoreScope.WORKLOAD: _WORKLOAD_SOURCES,
    ScoreScope.INFRASTRUCTURE: {
        _CS: frozenset({"kube-bench"}),
        _WS: frozenset(),
        _SC: frozenset(),
        _PC: frozenset(),
    },
}

# Trước 2026-12-10, Trivy là "nguồn chỉ báo vi phạm" (FAILURE_ONLY_SOURCES): mỗi
# CVE là một FAIL, không có PASS, nên base = passed/total gần 0 với mọi image có
# vài chục CVE. Phương án P2 thay bằng check theo image (collector/trivy.py):
# mọi nguồn giờ báo cả PASS lẫn FAIL, và CVE chỉ là chi tiết (finding_type).
