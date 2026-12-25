"""
Tests cho RuleBasedRecommender (Chặng 1 — feat/ai-rules).

Verify:
  - >= 20 rules (hiện 30), mỗi rule có template riêng, không dùng `security-context-full.yaml`
  - Khớp chính xác theo nguồn (Kyverno policy, Trivy check level / CVE, CIS control number)
  - Thống nhất tham chiếu CIS Kubernetes Benchmark v1.8 & CIS Amazon EKS Benchmark v1.2.0
  - Render template theo tên resource, container, image, namespace thật (không còn placeholder)
  - Mọi finding FAIL trong evidence thật 2026-12-10 và fixture `real_abc_20261207` đều khớp đúng rule và ra YAML hợp lệ
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from app.collector.fixtures import FixtureTrivyCollector
from app.models.finding import (
    ComplianceCategory,
    FindingStatus,
    FindingType,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.normalizer.mapper import NormalizerMapper, enrich_workload_metadata, merge_duplicates
from app.recommender import prompts
from app.recommender.rules import RULES, TEMPLATES_DIR, RuleBasedRecommender

EVIDENCE_20261210 = Path(__file__).parents[3] / "docs" / "evidence" / "aws" / "20261210T062126Z-smoke"
FIXTURE_ABC = Path(__file__).parents[1] / "fixtures" / "real_abc_20261207"

_PLACEHOLDER_PATTERNS = (
    re.compile(r"\bYOUR_[A-Z0-9_]+\b"),
    re.compile(r"\bCHANGE" + r"_ME\b"),
    re.compile(r"\bMY_PLATFORM\b"),
    re.compile(r"\$\{[a-zA-Z0-9_]+\}"),
)


def _assert_no_placeholders(yaml_text: str, context: str = "") -> None:
    for pat in _PLACEHOLDER_PATTERNS:
        m = pat.search(yaml_text)
        assert m is None, f"Leftover placeholder {m.group(0)!r} in {context}:\n{yaml_text}"


def _is_guidance_only(yaml_fix: str) -> bool:
    """Rule không đủ dữ liệu để viết bản vá đúng thì chỉ trả hướng dẫn dạng comment."""
    return all(not line.strip() or line.startswith("#") for line in yaml_fix.splitlines())


def _assert_valid_yaml(yaml_text: str, context: str = "") -> list:
    docs = [d for d in yaml.safe_load_all(yaml_text) if d is not None]
    assert docs, f"Rendered YAML produced no documents for {context}:\n{yaml_text}"
    return docs


def make_finding_with_id(
    finding_id: str,
    title: str = "Test",
    *,
    source: str = "kyverno",
    severity: Severity = Severity.HIGH,
    finding_type: FindingType = FindingType.CHECK,
    workload_kind: str | None = "Deployment",
    workload_name: str | None = "web-api",
    resource_kind: str = "Deployment",
    resource_name: str = "web-api",
    namespace: str | None = "compliance-test",
    description: str = "Test description",
    raw_metadata: dict | None = None,
) -> UnifiedComplianceFinding:
    return UnifiedComplianceFinding(
        finding_id=finding_id,
        source=source,  # type: ignore[arg-type]
        category=ComplianceCategory.WORKLOAD_SECURITY,
        severity=severity,
        status=FindingStatus.FAIL,
        resource=K8sResource(kind=resource_kind, name=resource_name, namespace=namespace),
        workload_kind=workload_kind,
        workload_name=workload_name,
        finding_type=finding_type,
        title=title,
        description=description,
        raw_metadata=raw_metadata,
    )


def _finding_from_api_row(row: dict) -> UnifiedComplianceFinding:
    return UnifiedComplianceFinding(
        finding_id=row["finding_id"],
        source=row["source"],
        category=ComplianceCategory(row["category"]),
        severity=Severity(row["severity"]),
        status=FindingStatus(row["status"]),
        finding_type=FindingType(row.get("finding_type") or "check"),
        resource=K8sResource(
            kind=row["resource_kind"],
            name=row["resource_name"],
            namespace=row.get("resource_namespace"),
        ),
        workload_kind=row.get("workload_kind"),
        workload_name=row.get("workload_name"),
        title=row["title"],
        description=row.get("description") or "",
    )


# Sample finding đại diện cho từng rule trong RULES (đảm bảo 100% rule đều có test)
_RULE_SAMPLES: dict[str, UnifiedComplianceFinding] = {
    "require-run-as-non-root": make_finding_with_id(
        "KYV-require-run-as-non-root-0950b346",
        title="Policy violation: require-run-as-non-root",
        raw_metadata={"policy": "require-run-as-non-root", "container_name": "app", "image": "library/nginx:latest"},
    ),
    "disallow-privilege-escalation": make_finding_with_id(
        "KYV-disallow-privilege-escalation-b6bb7733",
        title="Policy violation: disallow-privilege-escalation",
        raw_metadata={"policy": "disallow-privilege-escalation", "container_name": "app"},
    ),
    "require-read-only-rootfs": make_finding_with_id(
        "KYV-require-read-only-rootfs-075b8078",
        title="Policy violation: require-read-only-rootfs",
        raw_metadata={"policy": "require-read-only-rootfs", "container_name": "app"},
    ),
    "drop-all-capabilities": make_finding_with_id(
        "KYV-drop-all-capabilities-e1f78bd5",
        title="Policy violation: drop-all-capabilities",
        raw_metadata={"policy": "drop-all-capabilities", "container_name": "app"},
    ),
    "disallow-latest-tag": make_finding_with_id(
        "KYV-disallow-latest-tag-59d5e4c1",
        title="Policy violation: disallow-latest-tag",
        raw_metadata={"policy": "disallow-latest-tag", "container_name": "app", "image": "library/nginx:latest"},
    ),
    "trivy-image-critical": make_finding_with_id(
        "TRV-IMG-CRITICAL-143595de",
        source="trivy",
        severity=Severity.CRITICAL,
        finding_type=FindingType.CHECK,
        title="Image has no fixable CRITICAL vulnerabilities",
        resource_kind="ReplicaSet",
        resource_name="workload-c-fair-67b58946f7",
        workload_name="workload-c-fair",
        raw_metadata={
            "check_level": "critical",
            "fixable_count": 2,
            "vulnerability_ids": ["CVE-2024-37371", "CVE-2024-45491"],
            "container_name": "app",
            "image": "nginxinc/nginx-unprivileged:1.24.0",
        },
    ),
    "trivy-image-high": make_finding_with_id(
        "TRV-IMG-HIGH-92249e9d",
        source="trivy",
        severity=Severity.HIGH,
        finding_type=FindingType.CHECK,
        title="Image has no fixable HIGH vulnerabilities",
        resource_kind="ReplicaSet",
        resource_name="workload-c-fair-67b58946f7",
        workload_name="workload-c-fair",
        raw_metadata={
            "check_level": "high",
            "fixable_count": 3,
            "vulnerability_ids": ["CVE-2020-16156", "CVE-2023-31484"],
            "container_name": "app",
            "image": "nginxinc/nginx-unprivileged:1.24.0",
        },
    ),
    "trivy-image-medium": make_finding_with_id(
        "TRV-IMG-MEDIUM-1b42bc7a",
        source="trivy",
        severity=Severity.MEDIUM,
        finding_type=FindingType.CHECK,
        title="Image has no fixable MEDIUM vulnerabilities",
        resource_kind="ReplicaSet",
        resource_name="workload-c-fair-67b58946f7",
        workload_name="workload-c-fair",
        raw_metadata={
            "check_level": "medium",
            "fixable_count": 5,
            "vulnerability_ids": ["CVE-2016-3709"],
            "container_name": "app",
            "image": "nginxinc/nginx-unprivileged:1.24.0",
        },
    ),
    "trivy-cve-vulnerability": make_finding_with_id(
        "TRV-CVE-2026-124851-deadbeef",
        source="trivy",
        severity=Severity.HIGH,
        finding_type=FindingType.VULNERABILITY,
        title="zstd vulnerability",
        resource_kind="ReplicaSet",
        resource_name="workload-a-poor-6d8c9f7b5d",
        workload_name="workload-a-poor",
        raw_metadata={
            "vulnerability_id": "CVE-2026-124851",
            "package": "libzstd1",
            "installed_version": "1.5.7+dfsg-1",
            "fixed_version": "1.5.7+dfsg-1+deb13u1",
            "container_name": "app",
            "image": "library/nginx:latest",
        },
    ),
    "require-resource-limits": make_finding_with_id(
        "KYV-require-resource-limits-ada25529",
        title="Policy violation: require-resource-limits",
        raw_metadata={"policy": "require-resource-limits", "container_name": "app"},
    ),
    "require-labels": make_finding_with_id(
        "KYV-require-labels-a1bf7e3d",
        title="Policy violation: require-labels",
        raw_metadata={"policy": "require-labels"},
    ),
    "require-probes": make_finding_with_id(
        "KYV-require-probes-70cc79e8",
        title="Policy violation: require-probes",
        raw_metadata={"policy": "require-probes", "container_name": "app"},
    ),
    "require-network-policy": make_finding_with_id(
        "KYV-require-network-policy-12345678",
        title="Policy violation: require-network-policy",
        raw_metadata={"policy": "require-network-policy"},
    ),
    "cis-1.2.1": make_finding_with_id(
        "CIS-1.2.1",
        source="kube-bench",
        title="CIS 1.2.1: Ensure that the --anonymous-auth argument is set to false",
        resource_kind="Node",
        resource_name="cluster",
        workload_kind=None,
        workload_name=None,
        namespace=None,
        raw_metadata={"test_number": "1.2.1"},
    ),
}

for _cis_num in (
    "3.1.1", "3.1.2", "3.1.3", "3.1.4",
    "3.2.1", "3.2.2", "3.2.3", "3.2.4", "3.2.5", "3.2.6", "3.2.7", "3.2.8", "3.2.9", "3.2.10", "3.2.11",
    "3.3.1",
):
    _RULE_SAMPLES[f"cis-{_cis_num}"] = make_finding_with_id(
        f"CIS-{_cis_num}",
        source="kube-bench",
        title=f"CIS {_cis_num}: EKS worker node check",
        resource_kind="Node",
        resource_name="cluster",
        workload_kind=None,
        workload_name=None,
        namespace=None,
        raw_metadata={"test_number": _cis_num},
    )


class TestRuleBasedRecommender:
    @pytest.fixture
    def recommender(self):
        return RuleBasedRecommender()

    def test_rule_count_meets_thesis_target_and_no_generic_template_abuse(self, recommender):
        stats = recommender.get_coverage_stats()
        assert stats["total_rules"] >= 20
        assert stats["total_rules"] == len(RULES)
        assert stats["categories"]["workload_security"] >= 4
        assert stats["categories"]["supply_chain"] >= 4
        assert stats["categories"]["platform_config"] >= 3
        assert stats["categories"]["cluster_security"] >= 16
        for key, rule in RULES.items():
            assert rule.yaml_template != "security-context-full.yaml", key
            template_path = TEMPLATES_DIR / rule.yaml_template
            assert template_path.exists(), f"Missing template for {key}: {rule.yaml_template}"
            # Raw template file phải tự hợp lệ về mặt YAML (validate-local.sh)
            _assert_valid_yaml(template_path.read_text(encoding="utf-8"), f"raw:{rule.yaml_template}")

    def test_every_rule_is_covered_by_unit_test_matrix(self):
        assert set(_RULE_SAMPLES.keys()) == set(RULES.keys())

    @pytest.mark.parametrize("rule_key", sorted(RULES.keys()))
    def test_every_rule_matches_and_renders_valid_yaml_without_placeholders(self, recommender, rule_key):
        finding = _RULE_SAMPLES[rule_key]
        rec = recommender.get_recommendation(finding)
        assert rec is not None, f"Rule {rule_key} did not match sample finding {finding.finding_id}"
        assert rec.rule_id == RULES[rule_key].rule_id
        assert len(rec.fix_description) > 10
        assert len(rec.reference) > 5
        _assert_no_placeholders(rec.yaml_fix, rule_key)
        if not _is_guidance_only(rec.yaml_fix):
            _assert_valid_yaml(rec.yaml_fix, rule_key)

    def test_matches_run_as_non_root_by_finding_id(self, recommender):
        finding = make_finding_with_id("KYV-require-run-as-non-root-abc12345")
        rec = recommender.get_recommendation(finding)
        assert rec is not None
        assert rec.rule_id == "WS-001"
        assert "runAsNonRoot" in rec.yaml_fix
        assert "5.2.7" in rec.reference

    def test_disallow_privilege_escalation_only_patches_privilege_escalation(self, recommender):
        """Lab 3 regression: WS-002 không được gộp thêm runAsNonRoot làm hỏng nginx:latest."""
        finding = make_finding_with_id(
            "KYV-disallow-privilege-escalation-b6bb7733",
            workload_name="workload-a-poor",
            resource_name="workload-a-poor",
            raw_metadata={"policy": "disallow-privilege-escalation", "container_name": "app"},
        )
        rec = recommender.get_recommendation(finding)
        assert rec is not None
        assert rec.rule_id == "WS-002"
        docs = _assert_valid_yaml(rec.yaml_fix, "WS-002")
        pod_spec = docs[0]["spec"]["template"]["spec"]
        assert "securityContext" not in pod_spec
        c0 = pod_spec["containers"][0]
        assert c0["name"] == "app"
        assert c0["securityContext"] == {"allowPrivilegeEscalation": False}

    def test_matches_disallow_latest_tag_with_real_image(self, recommender):
        finding = make_finding_with_id(
            "KYV-disallow-latest-tag-def67890",
            workload_name="workload-a-poor",
            resource_name="workload-a-poor",
            raw_metadata={
                "policy": "disallow-latest-tag",
                "container_name": "app",
                "image": "library/nginx:latest",
                "image_digest": "sha256:" + "a" * 64,
            },
        )
        rec = recommender.get_recommendation(finding)
        assert rec is not None
        assert rec.rule_id == "SC-001"
        assert "5.4.1" not in rec.reference  # CIS 5.4.1 là Secrets as files, không phải image tag
        docs = _assert_valid_yaml(rec.yaml_fix, "SC-001")
        img = docs[0]["spec"]["template"]["spec"]["containers"][0]["image"]
        assert img == "library/nginx@sha256:" + "a" * 64

    def test_matches_by_title_keyword_within_kyverno_scope(self, recommender):
        finding = make_finding_with_id(
            "KYV-unknown-policy-xyz123",
            title="Container runs as root",
        )
        rec = recommender.get_recommendation(finding)
        assert rec is not None
        assert rec.rule_id == "WS-001"

    def test_returns_none_for_unknown_finding(self, recommender):
        finding = make_finding_with_id("UNKNOWN-completely-unknown-policy-abc")
        assert recommender.get_recommendation(finding) is None

    def test_trivy_high_and_medium_checks_are_not_mislabeled_as_critical(self, recommender):
        high = _RULE_SAMPLES["trivy-image-high"]
        medium = _RULE_SAMPLES["trivy-image-medium"]
        rec_h = recommender.get_recommendation(high)
        rec_m = recommender.get_recommendation(medium)
        assert rec_h is not None and rec_h.rule_id == "SC-003"
        assert rec_m is not None and rec_m.rule_id == "SC-004"
        assert "critical" not in rec_h.title.lower()
        assert "critical" not in rec_m.title.lower()
        assert "nginxinc/nginx-unprivileged" in rec_h.yaml_fix
        assert "nginxinc/nginx-unprivileged" in rec_m.yaml_fix

    def test_cis_1_2_1_vs_cis_3_2_1_no_collision(self, recommender):
        cp = make_finding_with_id(
            "CIS-1.2.1",
            source="kube-bench",
            title="CIS 1.2.1: anonymous-auth is true",
            namespace=None,
            workload_kind=None,
            workload_name=None,
        )
        kubelet = make_finding_with_id(
            "CIS-3.2.1",
            source="kube-bench",
            title="CIS 3.2.1: Ensure that the Anonymous Auth is Not Enabled (Automated)",
            namespace=None,
            workload_kind=None,
            workload_name=None,
        )
        rec_cp = recommender.get_recommendation(cp)
        rec_kl = recommender.get_recommendation(kubelet)
        assert rec_cp is not None and rec_cp.rule_id == "CS-001"
        assert rec_kl is not None and rec_kl.rule_id == "CS-321"
        assert "kube-apiserver" in rec_cp.yaml_fix
        docs_kl = _assert_valid_yaml(rec_kl.yaml_fix, "CIS-3.2.1")
        assert docs_kl[0]["kind"] == "NodeConfig"
        assert docs_kl[0]["spec"]["kubelet"]["config"]["authentication"]["anonymous"]["enabled"] is False
        assert "cannot be fixed via workload" in rec_kl.fix_description.lower()

    def test_cis_references_consistent_between_rules_and_prompts(self):
        # CIS 5.4.1 là Secrets as files — không xuất hiện ở bất kỳ rule image/CVE nào
        for key in ("disallow-latest-tag", "trivy-image-critical", "trivy-image-high", "trivy-image-medium"):
            assert "5.4.1" not in RULES[key].reference
        assert "5.4.1: Prefer using secrets as files" in prompts.CIS_BENCHMARK_CONTEXT
        # CIS K8s v1.8 Section 5.2 khớp thống nhất giữa rules.py và prompts.py
        assert "5.2.6" in RULES["disallow-privilege-escalation"].reference
        assert "5.2.6: Minimize the admission of containers with allowPrivilegeEscalation" in prompts.CIS_BENCHMARK_CONTEXT
        assert "5.2.7" in RULES["require-run-as-non-root"].reference
        assert "5.2.7: Minimize the admission of root containers" in prompts.CIS_BENCHMARK_CONTEXT
        assert "5.2.9" in RULES["drop-all-capabilities"].reference
        assert "5.2.9: Minimize the admission of containers with added capabilities" in prompts.CIS_BENCHMARK_CONTEXT
        assert "3.2.1" in RULES["cis-3.2.1"].reference
        assert "3.2.1" in prompts.CIS_BENCHMARK_CONTEXT


class TestEvidenceAndFixtureRendering:
    """Chặng 1 mục 4: mọi finding FAIL trong evidence thật và fixture A/B/C khớp đúng rule & YAML hợp lệ."""

    @pytest.fixture
    def recommender(self):
        return RuleBasedRecommender()

    def test_all_fail_findings_in_20261210_smoke_evidence_match_expected_rules(self, recommender):
        assert EVIDENCE_20261210.is_dir(), f"Evidence directory missing: {EVIDENCE_20261210}"

        expected_kyverno = {
            "require-run-as-non-root": "WS-001",
            "disallow-privilege-escalation": "WS-002",
            "require-read-only-rootfs": "WS-003",
            "drop-all-capabilities": "WS-004",
            "disallow-latest-tag": "SC-001",
            "require-resource-limits": "PC-001",
            "require-labels": "PC-002",
            "require-probes": "PC-003",
        }
        expected_trivy_check = {
            "critical": "SC-002",
            "high": "SC-003",
            "medium": "SC-004",
        }
        expected_cis_fail = {
            "CIS-3.2.1": "CS-321",
            "CIS-3.2.2": "CS-322",
            "CIS-3.2.6": "CS-326",
        }

        evidence_files = [
            "findings-kyverno-fail.json",
            "findings-workload-a-poor-kyverno.json",
            "findings-workload-c-fair-kyverno.json",
            "findings-workload-c-fair-trivy.json",
            "findings-workload-a-poor-trivy-cves.json",
            "findings-workload-c-fair-trivy-cves.json",
            "findings-kube-bench.json",
        ]

        checked_fails = 0
        for fname in evidence_files:
            rows = json.loads((EVIDENCE_20261210 / fname).read_text(encoding="utf-8"))["data"]["findings"]
            for row in rows:
                finding = _finding_from_api_row(row)
                if fname == "findings-kube-bench.json":
                    # Kiểm tất cả 16 check kube-bench EKS đều có rule đúng đối tượng (không dùng Deployment)
                    rec = recommender.get_recommendation(finding)
                    assert rec is not None, f"Missing rule for kube-bench {finding.finding_id}"
                    assert rec.rule_id.startswith("CS-3"), (finding.finding_id, rec.rule_id)
                    _assert_no_placeholders(rec.yaml_fix, finding.finding_id)
                    docs = _assert_valid_yaml(rec.yaml_fix, finding.finding_id)
                    assert docs[0].get("kind") != "Deployment", f"kube-bench {finding.finding_id} must not output Deployment YAML"

                if finding.status != FindingStatus.FAIL:
                    continue

                checked_fails += 1
                rec = recommender.get_recommendation(finding)
                assert rec is not None, f"FAIL finding {finding.finding_id} in {fname} matched no rule"
                _assert_no_placeholders(rec.yaml_fix, f"{fname}:{finding.finding_id}")
                if _is_guidance_only(rec.yaml_fix):
                    assert rec.rule_id == "SC-001"  # evidence cũ không có digest
                    continue
                docs = _assert_valid_yaml(rec.yaml_fix, f"{fname}:{finding.finding_id}")

                if finding.source == "kyverno":
                    policy = finding.title.removeprefix("Policy violation: ").strip()
                    assert rec.rule_id == expected_kyverno[policy], (finding.finding_id, rec.rule_id)
                    assert docs[0]["metadata"]["name"] == finding.workload_name
                    assert docs[0]["metadata"]["namespace"] == finding.resource.namespace
                elif finding.source == "trivy" and finding.finding_type == FindingType.CHECK:
                    assert rec.rule_id == expected_trivy_check[finding.severity.value]
                    assert docs[0]["metadata"]["name"] == finding.workload_name
                    assert docs[0]["spec"]["template"]["spec"]["containers"][0]["name"] == "app"
                    assert "nginxinc/nginx-unprivileged" in rec.yaml_fix
                elif finding.source == "trivy" and finding.finding_type == FindingType.VULNERABILITY:
                    assert rec.rule_id == "SC-005"
                    assert docs[0]["metadata"]["name"] == finding.workload_name
                elif finding.source == "kube-bench":
                    assert rec.rule_id == expected_cis_fail[finding.finding_id]
                    assert docs[0]["kind"] == "NodeConfig"
                    assert "cannot be fixed via workload" in rec.fix_description.lower()

        assert checked_fails >= 200  # 10 + 7 + 3 + 3 + 13 + 179 + 3 = 218 FAIL findings

    async def test_render_abc_workloads_from_real_abc_20261207_fixture(self, recommender, tmp_path):
        """Render template cho A, B, C từ fixture real_abc_20261207 sau khi enrich metadata."""
        from tests.test_scorer.test_real_abc import _kyverno, _report

        for wl, expected_img in (
            ("a-poor", "library/nginx:latest"),
            ("c-fair", "nginxinc/nginx-unprivileged:1.24.0"),
            ("b-excellent", "nginxinc/nginx-unprivileged:1.27.0"),
        ):
            report = _report(wl)
            (tmp_path / "vulnerabilityreports.json").write_text(
                json.dumps({"items": [report]}), encoding="utf-8"
            )
            trivy = await FixtureTrivyCollector(tmp_path).collect_result("compliance-test")
            unified = enrich_workload_metadata(
                merge_duplicates(NormalizerMapper().normalize_all(trivy.findings) + _kyverno(wl))
            )

            # Kyverno findings của workload đều được enrich container_name="app" và image thật từ Trivy
            kyv_findings = [f for f in unified if f.source == "kyverno"]
            assert kyv_findings
            for kf in kyv_findings:
                assert kf.raw_metadata is not None
                assert kf.raw_metadata["container_name"] == "app"
                assert kf.raw_metadata["image"] == expected_img

            fail_findings = [f for f in unified if f.status == FindingStatus.FAIL]
            for ff in fail_findings:
                rec = recommender.get_recommendation(ff)
                assert rec is not None, f"{wl}: no rule for {ff.finding_id}"
                _assert_no_placeholders(rec.yaml_fix, f"{wl}:{ff.finding_id}")
                if _is_guidance_only(rec.yaml_fix):
                    assert rec.rule_id == "SC-001"  # fixture cũ không có digest của A
                    continue
                docs = _assert_valid_yaml(rec.yaml_fix, f"{wl}:{ff.finding_id}")
                assert docs[0]["metadata"]["name"] == f"workload-{wl}"
                assert docs[0]["metadata"]["namespace"] == "compliance-test"
                containers = docs[0].get("spec", {}).get("template", {}).get("spec", {}).get("containers")
                if containers:
                    assert containers[0]["name"] == "app"
