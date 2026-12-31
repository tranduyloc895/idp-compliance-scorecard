"""
Rule-based recommender — 30 rules cho các vi phạm Kubernetes, Trivy và CIS EKS thực tế.

Phân bổ:
  - 8 Kyverno ClusterPolicies của nền tảng (WS-001..004, SC-001, PC-001..003)
  - 1 NetworkPolicy (CS-004)
  - 4 Trivy Supply Chain rules: 3 check theo image P2 (CRITICAL/HIGH/MEDIUM) + 1 CVE chi tiết (SC-002..005)
  - 16 CIS Amazon EKS Benchmark v1.2.0 worker-node controls mà kube-bench chạy thật trên EKS (CS-311..331)
  - 1 CIS Kubernetes Benchmark v1.8 control-plane check (CIS 1.2.1 -> CS-001)

Nguồn chuẩn tham chiếu (thống nhất với `app/recommender/prompts.py`):
  - CIS Kubernetes Benchmark v1.8 (Section 1, 4, 5)
  - CIS Amazon EKS Benchmark v1.2.0 (Section 3 — Worker Nodes, kube-bench v0.8.0 `--benchmark eks-1.2.0`)
  - NSA/CISA Kubernetes Hardening Guide v1.2 (2022)
  - NIST SP 800-190 Application Container Security Guide

Matching ưu tiên khớp chính xác theo nguồn:
  1. Kyverno: tên policy (`raw_metadata["policy"]` hoặc tiền tố `KYV-<policy>-`)
  2. Trivy: phân biệt rõ check theo image (`TRV-IMG-<LEVEL>`) và CVE (`finding_type=vulnerability`)
  3. kube-bench: số control CIS chính xác (`raw_metadata["test_number"]` hoặc `CIS-<num>`)
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from string import Template

from app.models.finding import FindingType, UnifiedComplianceFinding
from app.models.recommendation import RuleRecommendation

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).parent / "templates"

_RE_KYV_ID = re.compile(r"^KYV-(.+)-[0-9a-f]{8}$", re.IGNORECASE)
_RE_KYV_TITLE = re.compile(r"^Policy (?:violation|passed|check):\s*(.+)$", re.IGNORECASE)
_RE_TRV_IMG_ID = re.compile(r"^TRV-IMG-(CRITICAL|HIGH|MEDIUM)\b", re.IGNORECASE)
_RE_TRV_CVE_ID = re.compile(r"^TRV-((?:CVE|GHSA|RUSTSEC|GO|PYSEC|DSA|USN|RHSA)-[A-Z0-9-]+)", re.IGNORECASE)
_RE_CIS_ID = re.compile(r"^CIS-(\d+(?:\.\d+)+)$", re.IGNORECASE)
_RE_CIS_TITLE = re.compile(r"\bCIS\s+(\d+(?:\.\d+)+)\b", re.IGNORECASE)
_RE_DESC_IMAGE = re.compile(r"\[Image:\s*([^\]]+)\]|in image\s+([^\s(]+)")
_RE_DESC_CONTAINER = re.compile(r"\(container\s+([^)\s]+)\)")
_RE_DESC_PKG = re.compile(r"\[Package:\s*(\S+)\s+(\S+)→fix:\s*([^\]]+)\]")
_RE_DESC_CVES = re.compile(r"\(container\s+[^)]+\):\s*(.+)$")
_RE_RS_SUFFIX = re.compile(r"-[a-f0-9]{8,10}$")

# Đường dẫn hầu hết image cần ghi khi rootfs chỉ đọc: file tạm và PID/socket.
_DEFAULT_WRITABLE_PATHS = ("/tmp", "/var/run")
# Đường dẫn riêng đã kiểm chứng theo image (tên repository, không gồm registry).
_IMAGE_WRITABLE_PATHS = {"nginx": ("/var/cache/nginx",)}


def _volume_name(path: str) -> str:
    return "writable" + path.replace("/", "-")


@dataclass(frozen=True)
class Rule:
    """Định nghĩa 1 rule-based recommendation."""

    rule_id: str
    title: str
    fix_description: str
    yaml_template: str  # Filename trong templates/ directory
    reference: str  # Verified CIS / NSA / NIST reference
    source_scope: str = "kyverno"  # "kyverno" | "trivy" | "kube-bench"
    # Scoped fallback keywords (chỉ dùng cho Kyverno khi policy không nằm trong danh sách chuẩn)
    keywords: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 30 Rules — 8 Kyverno + 1 NetworkPolicy + 4 Trivy + 16 CIS EKS + 1 CIS CP
# ---------------------------------------------------------------------------
RULES: dict[str, Rule] = {
    # -----------------------------------------------------------------------
    # Workload Security (Kyverno policies)
    # -----------------------------------------------------------------------
    "require-run-as-non-root": Rule(
        rule_id="WS-001",
        title="Container runs as root (UID 0)",
        fix_description=(
            "Set securityContext.runAsNonRoot: true and a non-zero runAsUser (e.g., 1000) "
            "on the pod or container. If the current base image requires root (e.g., nginx binding "
            "port 80), switch to an unprivileged variant (e.g., nginxinc/nginx-unprivileged on port 8080)."
        ),
        yaml_template="run-as-non-root.yaml",
        reference="CIS Kubernetes Benchmark v1.8 5.2.7 | NSA/CISA Kubernetes Hardening Guide v1.2",
        source_scope="kyverno",
        keywords=["require-run-as-non-root", "run-as-non-root", "runs as root", "runasnonroot"],
    ),
    "disallow-privilege-escalation": Rule(
        rule_id="WS-002",
        title="Container allows privilege escalation",
        fix_description=(
            "Set securityContext.allowPrivilegeEscalation: false on every container to prevent "
            "processes from gaining additional privileges (e.g., via setuid binaries)."
        ),
        yaml_template="disallow-privilege-escalation.yaml",
        reference="CIS Kubernetes Benchmark v1.8 5.2.6 | NIST SP 800-190 Section 4.2",
        source_scope="kyverno",
        keywords=["disallow-privilege-escalation", "privilege-escalation", "allowprivilegeescalation"],
    ),
    "require-read-only-rootfs": Rule(
        rule_id="WS-003",
        title="Container has writable root filesystem",
        fix_description=(
            "Set securityContext.readOnlyRootFilesystem: true on the container and mount "
            "emptyDir volumes for any writable paths required at runtime (such as /tmp or /var/cache)."
        ),
        yaml_template="read-only-rootfs.yaml",
        reference="NSA/CISA Kubernetes Hardening Guide v1.2 | Kubernetes Pod Security Best Practices",
        source_scope="kyverno",
        keywords=["require-read-only-rootfs", "read-only-rootfs", "readonlyrootfilesystem"],
    ),
    "drop-all-capabilities": Rule(
        rule_id="WS-004",
        title="Container does not drop all Linux capabilities",
        fix_description=(
            "Set securityContext.capabilities.drop: [ALL] on every container. Only add back "
            "specific capabilities (e.g., NET_BIND_SERVICE) if strictly required."
        ),
        yaml_template="drop-capabilities.yaml",
        reference="CIS Kubernetes Benchmark v1.8 5.2.8, 5.2.9 | NSA/CISA Kubernetes Hardening Guide v1.2",
        source_scope="kyverno",
        keywords=["drop-all-capabilities", "drop-capabilities", "capabilities"],
    ),
    # -----------------------------------------------------------------------
    # Supply Chain (Kyverno + Trivy P2 image checks + Trivy CVE details)
    # -----------------------------------------------------------------------
    "disallow-latest-tag": Rule(
        rule_id="SC-001",
        title="Container uses mutable ':latest' or untagged image",
        fix_description=(
            "Replace ':latest' (or missing tag) with a pinned release version tag or an immutable "
            "SHA256 digest (@sha256:...) so deployments are reproducible and auditable."
        ),
        yaml_template="disallow-latest-tag.yaml",
        reference="NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2 | CIS Kubernetes Benchmark v1.8 5.5.1",
        source_scope="kyverno",
        keywords=["disallow-latest-tag", "latest-tag", "latest tag", "image tag"],
    ),
    "trivy-image-critical": Rule(
        rule_id="SC-002",
        title="Container image has fixable CRITICAL vulnerabilities",
        fix_description=(
            "Upgrade the base image or vulnerable OS/application packages in the Dockerfile immediately "
            "(target SLA: 24h), rebuild via CI with the Trivy CRITICAL gate enabled, and deploy the "
            "new immutable image tag/digest. Changing only the tag name without rebuilding will not fix CVEs."
        ),
        yaml_template="trivy-image-upgrade.yaml",
        reference="NIST NVD CVE Database | NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2",
        source_scope="trivy",
    ),
    "trivy-image-high": Rule(
        rule_id="SC-003",
        title="Container image has fixable HIGH vulnerabilities",
        fix_description=(
            "Upgrade the affected packages or bump the base image in the Dockerfile (e.g., apk upgrade "
            "or apt-get upgrade), rebuild via CI with Trivy scanning, and roll out the patched image "
            "tag/digest (target SLA: 7 days)."
        ),
        yaml_template="trivy-image-upgrade.yaml",
        reference="NIST NVD CVE Database | NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2",
        source_scope="trivy",
    ),
    "trivy-image-medium": Rule(
        rule_id="SC-004",
        title="Container image has fixable MEDIUM vulnerabilities",
        fix_description=(
            "Schedule a base image update or package upgrade in the Dockerfile during the next maintenance "
            "window, verify with 'trivy image --severity MEDIUM --ignore-unfixed', and roll out the rebuilt image."
        ),
        yaml_template="trivy-image-upgrade.yaml",
        reference="NIST NVD CVE Database | NIST SP 800-190 Section 4.1",
        source_scope="trivy",
    ),
    "trivy-cve-vulnerability": Rule(
        rule_id="SC-005",
        title="Container image package vulnerability (CVE)",
        fix_description=(
            "Update the vulnerable package to its fixed version in the Dockerfile (or upgrade to a "
            "patched minimal/distroless base image), rebuild via CI, and update the workload image digest."
        ),
        yaml_template="trivy-cve-fix.yaml",
        reference="NIST NVD CVE Database | NIST SP 800-190 Section 4.1",
        source_scope="trivy",
    ),
    # -----------------------------------------------------------------------
    # Platform Config (Kyverno policies)
    # -----------------------------------------------------------------------
    "require-resource-limits": Rule(
        rule_id="PC-001",
        title="Container has no CPU/Memory resource limits",
        fix_description=(
            "Define resources.requests and resources.limits (cpu and memory) on every container "
            "to prevent noisy-neighbor resource exhaustion and enable predictable scheduling."
        ),
        yaml_template="resource-limits.yaml",
        reference="Kubernetes Resource Management Best Practices | NSA/CISA Kubernetes Hardening Guide v1.2",
        source_scope="kyverno",
        keywords=["require-resource-limits", "resource-limits", "resource limits", "no limits"],
    ),
    "require-labels": Rule(
        rule_id="PC-002",
        title="Workload missing required Kubernetes standard labels",
        fix_description=(
            "Add app.kubernetes.io/name and app.kubernetes.io/version under metadata.labels "
            "for consistent service discovery, observability, and GitOps tracking."
        ),
        yaml_template="require-labels.yaml",
        reference="Kubernetes Recommended Labels | Platform Config Standard",
        source_scope="kyverno",
        keywords=["require-labels", "missing labels", "app.kubernetes.io"],
    ),
    "require-probes": Rule(
        rule_id="PC-003",
        title="Deployment missing liveness or readiness probes",
        fix_description=(
            "Add both readinessProbe and livenessProbe (httpGet) on every container so Kubernetes "
            "only routes traffic to ready pods and automatically restarts unhealthy containers."
        ),
        yaml_template="require-probes.yaml",
        reference="Kubernetes Probe Best Practices | Platform Config Standard",
        source_scope="kyverno",
        keywords=["require-probes", "missing probes", "liveness", "readiness"],
    ),
    # -----------------------------------------------------------------------
    # Cluster Security — NetworkPolicy + Control Plane + 16 EKS Worker Node CIS controls
    # -----------------------------------------------------------------------
    "require-network-policy": Rule(
        rule_id="CS-004",
        title="Namespace lacks NetworkPolicy (unrestricted pod traffic)",
        fix_description=(
            "Create a default-deny NetworkPolicy for the namespace and add explicit egress (DNS) "
            "and ingress allow rules only for required service-to-service communication."
        ),
        yaml_template="network-policy.yaml",
        reference="CIS Kubernetes Benchmark v1.8 5.3.2 | NSA/CISA Kubernetes Hardening Guide v1.2",
        source_scope="kyverno",
        keywords=["require-network-policy", "network-policy", "networkpolicy", "no network policy"],
    ),
    "cis-1.2.1": Rule(
        rule_id="CS-001",
        title="API server allows anonymous authentication",
        fix_description=(
            "Cannot be fixed via workload YAML. On self-managed Kubernetes, set --anonymous-auth=false "
            "on kube-apiserver. On Amazon EKS, the control plane is AWS-managed and flags cannot be edited; "
            "mitigate by enabling private cluster endpoint / CIDR restrictions and ensuring no RBAC binding "
            "grants privileges to system:anonymous."
        ),
        yaml_template="cis-apiserver-anonymous-auth.yaml",
        reference="CIS Kubernetes Benchmark v1.8 1.2.1 | NSA/CISA Kubernetes Hardening Guide v1.2",
        source_scope="kube-bench",
    ),
    # --- CIS Amazon EKS Benchmark v1.2.0 — Section 3.1: Worker Node Config Files ---
    "cis-3.1.1": Rule(
        rule_id="CS-311",
        title="EKS node kubeconfig file permissions too permissive",
        fix_description=(
            "Cannot be fixed via workload YAML. Enforce chmod 644 (or 600) on /var/lib/kubelet/kubeconfig "
            "via EKS Managed Node Group EC2 Launch Template user data. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-node-file-permissions.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.1.1 | CIS Kubernetes Benchmark v1.8 4.1.1",
        source_scope="kube-bench",
    ),
    "cis-3.1.2": Rule(
        rule_id="CS-312",
        title="EKS node kubelet kubeconfig ownership not root:root",
        fix_description=(
            "Cannot be fixed via workload YAML. Enforce chown root:root on /var/lib/kubelet/kubeconfig "
            "via EKS Managed Node Group EC2 Launch Template user data. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-node-file-ownership.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.1.2 | CIS Kubernetes Benchmark v1.8 4.1.2",
        source_scope="kube-bench",
    ),
    "cis-3.1.3": Rule(
        rule_id="CS-313",
        title="EKS node kubelet config file permissions too permissive",
        fix_description=(
            "Cannot be fixed via workload YAML. Enforce chmod 644 (or 600) on the kubelet configuration file "
            "via EKS Managed Node Group EC2 Launch Template user data. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-node-file-permissions.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.1.3 | CIS Kubernetes Benchmark v1.8 4.1.9",
        source_scope="kube-bench",
    ),
    "cis-3.1.4": Rule(
        rule_id="CS-314",
        title="EKS node kubelet config file ownership not root:root",
        fix_description=(
            "Cannot be fixed via workload YAML. Enforce chown root:root on the kubelet configuration file "
            "via EKS Managed Node Group EC2 Launch Template user data. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-node-file-ownership.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.1.4 | CIS Kubernetes Benchmark v1.8 4.1.10",
        source_scope="kube-bench",
    ),
    # --- CIS Amazon EKS Benchmark v1.2.0 — Section 3.2: Kubelet ---
    "cis-3.2.1": Rule(
        rule_id="CS-321",
        title="EKS kubelet allows anonymous authentication",
        fix_description=(
            "Cannot be fixed via workload Pod/Deployment YAML. Configure kubelet authentication.anonymous.enabled: false "
            "via an AL2023 NodeConfig (application/node.eks.aws) in the EKS Managed Node Group EC2 Launch Template "
            "(infrastructure/02-cluster-eks/) and roll the node group. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-anonymous-auth.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.1 | CIS Kubernetes Benchmark v1.8 4.2.1",
        source_scope="kube-bench",
    ),
    "cis-3.2.2": Rule(
        rule_id="CS-322",
        title="EKS kubelet authorization mode is not restricted to Webhook",
        fix_description=(
            "Cannot be fixed via workload Pod/Deployment YAML. Set kubelet authorization.mode: Webhook "
            "(never AlwaysAllow) via an AL2023 NodeConfig in the EKS Managed Node Group EC2 Launch Template "
            "(infrastructure/02-cluster-eks/) and roll the node group. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-authorization-mode.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.2 | CIS Kubernetes Benchmark v1.8 4.2.2",
        source_scope="kube-bench",
    ),
    "cis-3.2.3": Rule(
        rule_id="CS-323",
        title="EKS kubelet client CA file not explicitly verified",
        fix_description=(
            "Cannot be fixed via workload YAML. Set authentication.x509.clientCAFile: /etc/kubernetes/pki/ca.crt "
            "in the EKS Managed Node Group AL2023 NodeConfig. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-client-ca.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.3 | CIS Kubernetes Benchmark v1.8 4.2.3",
        source_scope="kube-bench",
    ),
    "cis-3.2.4": Rule(
        rule_id="CS-324",
        title="EKS kubelet read-only port not explicitly disabled",
        fix_description=(
            "Cannot be fixed via workload YAML. Set readOnlyPort: 0 in the EKS Managed Node Group AL2023 "
            "NodeConfig so unauthenticated read-only metrics/pod info cannot be served on port 10255. "
            "Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-read-only-port.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.4 | CIS Kubernetes Benchmark v1.8 4.2.4",
        source_scope="kube-bench",
    ),
    "cis-3.2.5": Rule(
        rule_id="CS-325",
        title="EKS kubelet streaming connection idle timeout is disabled (0)",
        fix_description=(
            "Cannot be fixed via workload YAML. Set streamingConnectionIdleTimeout (e.g., 5m) in the "
            "EKS Managed Node Group AL2023 NodeConfig to close idle exec/attach/port-forward streams. "
            "Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-streaming-timeout.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.5 | CIS Kubernetes Benchmark v1.8 4.2.5",
        source_scope="kube-bench",
    ),
    "cis-3.2.6": Rule(
        rule_id="CS-326",
        title="EKS kubelet protectKernelDefaults is not enabled",
        fix_description=(
            "Cannot be fixed via workload Pod/Deployment YAML. Enable protectKernelDefaults: true in the "
            "EKS Managed Node Group AL2023 NodeConfig (infrastructure/02-cluster-eks/) AND ensure required "
            "kernel sysctls (vm.overcommit_memory=1, kernel.panic=10, kernel.panic_on_oops=1) are set first "
            "in launch template user data so kubelet starts cleanly. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-protect-kernel-defaults.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.6 | CIS Kubernetes Benchmark v1.8 4.2.6",
        source_scope="kube-bench",
    ),
    "cis-3.2.7": Rule(
        rule_id="CS-327",
        title="EKS kubelet makeIPTablesUtilChains is disabled",
        fix_description=(
            "Cannot be fixed via workload YAML. Ensure makeIPTablesUtilChains: true in the EKS Managed "
            "Node Group AL2023 NodeConfig. Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-iptables.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.7 | CIS Kubernetes Benchmark v1.8 4.2.7",
        source_scope="kube-bench",
    ),
    "cis-3.2.8": Rule(
        rule_id="CS-328",
        title="EKS kubelet --hostname-override flag check (EKS platform exception)",
        fix_description=(
            "Cannot be fixed via workload YAML and is NOT APPLICABLE on standard Amazon EKS: EKS worker nodes "
            "intentionally set --hostname-override to the EC2 private DNS name for AWS cloud-controller-manager "
            "node registration. Removing it breaks node join. Record as a documented EKS platform exception."
        ),
        yaml_template="eks-kubelet-hostname-override.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.8 | CIS Kubernetes Benchmark v1.8 4.2.8",
        source_scope="kube-bench",
    ),
    "cis-3.2.9": Rule(
        rule_id="CS-329",
        title="EKS kubelet eventRecordQPS not explicitly configured",
        fix_description=(
            "Cannot be fixed via workload YAML. Set eventRecordQPS (e.g., 5, or 0 for unlimited with audit "
            "sizing) in the EKS Managed Node Group AL2023 NodeConfig to prevent event flooding. "
            "Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-event-qps.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.9 | CIS Kubernetes Benchmark v1.8 4.2.9",
        source_scope="kube-bench",
    ),
    "cis-3.2.10": Rule(
        rule_id="CS-3210",
        title="EKS kubelet client certificate rotation disabled",
        fix_description=(
            "Cannot be fixed via workload YAML. Ensure rotateCertificates: true in the EKS Managed Node Group "
            "AL2023 NodeConfig (default on EKS AL2023). Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-rotate-certs.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.10 | CIS Kubernetes Benchmark v1.8 4.2.11",
        source_scope="kube-bench",
    ),
    "cis-3.2.11": Rule(
        rule_id="CS-3211",
        title="EKS kubelet server certificate rotation (RotateKubeletServerCertificate)",
        fix_description=(
            "Cannot be fixed via workload YAML. Enable serverTLSBootstrap: true in the EKS Managed Node Group "
            "AL2023 NodeConfig and ensure a CSR approver signs kubelet serving certificates. "
            "Not applicable on AWS Fargate or EKS Auto Mode."
        ),
        yaml_template="eks-kubelet-server-cert-rotation.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.2.11 | CIS Kubernetes Benchmark v1.8 4.2.12",
        source_scope="kube-bench",
    ),
    # --- CIS Amazon EKS Benchmark v1.2.0 — Section 3.3: Container-Optimized OS ---
    "cis-3.3.1": Rule(
        rule_id="CS-331",
        title="EKS worker nodes should use a container-optimized OS",
        fix_description=(
            "Cannot be fixed via workload YAML. Configure the EKS Managed Node Group in Terraform "
            "(infrastructure/02-cluster-eks/) to use ami_type = 'BOTTLEROCKET_x86_64' (immutable container OS) "
            "or AL2023 EKS-optimized AMI. Not applicable on AWS Fargate."
        ),
        yaml_template="eks-node-ami-type.yaml",
        reference="CIS Amazon EKS Benchmark v1.2.0 3.3.1",
        source_scope="kube-bench",
    ),
}

# Ánh xạ CIS Kubernetes v1.8 Worker Node (4.2.x) tương đương sang EKS 3.2.x
_CIS_EQUIVALENT_MAP: dict[str, str] = {
    "4.1.1": "cis-3.1.1",
    "4.1.2": "cis-3.1.2",
    "4.1.9": "cis-3.1.3",
    "4.1.10": "cis-3.1.4",
    "4.2.1": "cis-3.2.1",
    "4.2.2": "cis-3.2.2",
    "4.2.3": "cis-3.2.3",
    "4.2.4": "cis-3.2.4",
    "4.2.5": "cis-3.2.5",
    "4.2.6": "cis-3.2.6",
    "4.2.7": "cis-3.2.7",
    "4.2.8": "cis-3.2.8",
    "4.2.9": "cis-3.2.9",
    "4.2.11": "cis-3.2.10",
    "4.2.12": "cis-3.2.11",
}

_CIS_TARGET_FILES: dict[str, str] = {
    "3.1.1": "/var/lib/kubelet/kubeconfig",
    "3.1.2": "/var/lib/kubelet/kubeconfig",
    # Đường dẫn của Amazon Linux 2023 (PR #38); AL2 dùng kubelet-config.json.
    "3.1.3": "/etc/kubernetes/kubelet/config.json",
    "3.1.4": "/etc/kubernetes/kubelet/config.json",
}


class RuleBasedRecommender:
    """
    Sinh recommendation từ 30 predefined rules với exact matching theo nguồn
    và render template bằng tên resource, container, image, namespace thật.
    """

    def get_recommendation(
        self,
        finding: UnifiedComplianceFinding,
    ) -> RuleRecommendation | None:
        """
        Lấy rule-based recommendation cho finding.

        Returns:
            RuleRecommendation nếu có rule phù hợp, None nếu không.
        """
        rule = self._find_matching_rule(finding)
        if not rule:
            logger.debug(
                "No rule-based recommendation for finding: %s", finding.finding_id
            )
            return None

        ctx = self._build_template_context(finding)
        yaml_fix = self._render_template(self._select_template(rule, finding, ctx), ctx)
        title, fix_description = self._customize_text(rule, finding, ctx)

        return RuleRecommendation(
            finding_id=finding.finding_id,
            rule_id=rule.rule_id,
            title=title,
            fix_description=fix_description,
            yaml_fix=yaml_fix,
            reference=rule.reference,
        )

    def _find_matching_rule(
        self,
        finding: UnifiedComplianceFinding,
    ) -> Rule | None:
        """
        Khớp chính xác theo nguồn (tránh keyword collision giữa Kyverno/Trivy/CIS):
          1. Trivy: phân biệt check theo image (`TRV-IMG-<LEVEL>`) vs CVE (`finding_type=vulnerability`)
          2. kube-bench: khớp đúng số control CIS (`CIS-3.2.1` != `CIS-1.2.1`)
          3. Kyverno: khớp đúng tên policy (`raw_metadata["policy"]`, `KYV-<policy>-`, title)
             rồi mới fallback sang keyword nội bộ phạm vi Kyverno.
        """
        fid = finding.finding_id
        fid_upper = fid.upper()

        # 1. Trivy findings (strictly scoped to Trivy rules)
        if finding.source == "trivy" or fid_upper.startswith("TRV-"):
            return self._match_trivy(finding)

        # 2. kube-bench / CIS findings (strictly scoped to exact CIS control number)
        if finding.source == "kube-bench" or fid_upper.startswith("CIS-"):
            return self._match_kubebench(finding)

        # 3. Kyverno findings (exact policy name first, then scoped Kyverno keyword fallback)
        if finding.source == "kyverno" or fid_upper.startswith("KYV-"):
            return self._match_kyverno(finding)

        return None

    def _match_trivy(self, finding: UnifiedComplianceFinding) -> Rule | None:
        meta = finding.raw_metadata or {}
        fid = finding.finding_id

        # Check theo image P2: TRV-IMG-CRITICAL / HIGH / MEDIUM
        m_img = _RE_TRV_IMG_ID.match(fid)
        is_image_check = (
            bool(m_img)
            or "check_level" in meta
            or finding.finding_type == FindingType.CHECK
        )
        if is_image_check:
            level = str(
                meta.get("check_level")
                or (m_img.group(1) if m_img else "")
                or finding.severity.value
            ).lower()
            return RULES.get(f"trivy-image-{level}")

        # CVE chi tiết (finding_type = vulnerability)
        if finding.finding_type == FindingType.VULNERABILITY or fid.upper().startswith("TRV-"):
            return RULES["trivy-cve-vulnerability"]

        return None

    def _match_kubebench(self, finding: UnifiedComplianceFinding) -> Rule | None:
        meta = finding.raw_metadata or {}
        test_num = str(meta.get("test_number") or "").strip()

        if not test_num:
            m_id = _RE_CIS_ID.match(finding.finding_id.strip())
            if m_id:
                test_num = m_id.group(1)
            else:
                m_title = _RE_CIS_TITLE.search(finding.title)
                if m_title:
                    test_num = m_title.group(1)

        if not test_num:
            return None

        exact_key = f"cis-{test_num}"
        if exact_key in RULES:
            return RULES[exact_key]

        equiv_key = _CIS_EQUIVALENT_MAP.get(test_num)
        if equiv_key:
            return RULES.get(equiv_key)

        return None

    def _match_kyverno(self, finding: UnifiedComplianceFinding) -> Rule | None:
        meta = finding.raw_metadata or {}
        candidates: list[str] = []

        if meta.get("policy"):
            candidates.append(str(meta["policy"]).strip().lower())

        m_id = _RE_KYV_ID.match(finding.finding_id.strip())
        if m_id:
            candidates.append(m_id.group(1).strip().lower())

        m_title = _RE_KYV_TITLE.match(finding.title.strip())
        if m_title:
            candidates.append(m_title.group(1).strip().lower())

        # 1. Exact policy name lookup
        for name in candidates:
            rule = RULES.get(name)
            if rule and rule.source_scope == "kyverno":
                return rule

        # 2. Exact rule key prefix in finding_id (for truncated >30-char policy names)
        fid_lower = finding.finding_id.lower()
        for rule_key, rule in RULES.items():
            if rule.source_scope == "kyverno" and (
                fid_lower.startswith(f"kyv-{rule_key}-")
                or fid_lower == f"kyv-{rule_key}"
                or rule_key[:30] in candidates
            ):
                return rule

        # 3. Scoped keyword fallback (chỉ trong các rule Kyverno — không chạm Trivy/CIS)
        title_lower = finding.title.lower()
        desc_lower = finding.description.lower()
        for rule in RULES.values():
            if rule.source_scope != "kyverno":
                continue
            for keyword in rule.keywords:
                if keyword in fid_lower or keyword in title_lower or keyword in desc_lower:
                    return rule

        return None

    def _build_template_context(self, finding: UnifiedComplianceFinding) -> dict[str, str]:
        """Trích xuất giá trị thực tế từ finding + raw_metadata để render template không còn placeholder."""
        meta = finding.raw_metadata or {}

        raw_kind = finding.workload_kind or finding.resource.kind or "Deployment"
        if raw_kind in ("Deployment", "StatefulSet", "DaemonSet"):
            workload_kind = raw_kind
        else:
            # ReplicaSet / Pod thuộc Deployment -> patch lên Deployment
            workload_kind = "Deployment"

        raw_name = finding.workload_name or finding.resource.name or "workload"
        if not finding.workload_name and finding.resource.kind == "ReplicaSet":
            raw_name = _RE_RS_SUFFIX.sub("", raw_name) or raw_name
        workload_name = raw_name

        namespace = finding.resource.namespace or "default"

        # Container name: ưu tiên raw_metadata, fallback parse từ description, cuối cùng lấy workload_name
        container_name = str(meta.get("container_name") or "").strip()
        if not container_name:
            m_c = _RE_DESC_CONTAINER.search(finding.description)
            if m_c:
                container_name = m_c.group(1)
        if not container_name:
            container_name = workload_name

        # Image: ưu tiên raw_metadata, fallback parse từ description
        current_image = str(meta.get("image") or "").strip()
        if not current_image:
            m_img = _RE_DESC_IMAGE.search(finding.description)
            if m_img:
                current_image = (m_img.group(1) or m_img.group(2) or "").strip()
        if not current_image:
            current_image = f"{workload_name}:latest"

        # Spec thật (nếu có) có đủ registry; report của Trivy thì không.
        container = self._live_container(meta, container_name)
        current_image = str(container.get("image") or current_image)
        image_repo = self._strip_image_tag(current_image)
        digest = str(meta.get("image_digest") or "")
        pinned_image = f"{image_repo}@{digest}" if digest.startswith("sha256:") else ""
        ports = container.get("ports") or []
        http_port = str(ports[0]) if ports else "8080"
        patched_image = f"{image_repo}:patched"

        # Trivy image check fields
        severity_upper = str(
            meta.get("check_level") or finding.severity.value
        ).upper()
        vuln_ids = meta.get("vulnerability_ids")
        if isinstance(vuln_ids, list) and vuln_ids:
            shown = vuln_ids[:8]
            cves_summary = ", ".join(str(x) for x in shown)
            if len(vuln_ids) > 8:
                cves_summary += f" (+{len(vuln_ids) - 8} more)"
            fixable_count = str(meta.get("fixable_count", len(vuln_ids)))
        else:
            m_cves = _RE_DESC_CVES.search(finding.description)
            cves_summary = m_cves.group(1).strip() if m_cves else "run trivy image scan for full CVE list"
            fixable_count = str(meta.get("fixable_count") or "1+")

        # Trivy CVE vulnerability fields
        vuln_id = str(meta.get("vulnerability_id") or "").strip()
        if not vuln_id:
            m_v = _RE_TRV_CVE_ID.match(finding.finding_id)
            vuln_id = m_v.group(1) if m_v else finding.finding_id

        package = str(meta.get("package") or "").strip()
        installed_version = str(meta.get("installed_version") or "").strip()
        fixed_version = str(meta.get("fixed_version") or "").strip()
        if not package:
            m_pkg = _RE_DESC_PKG.search(finding.description)
            if m_pkg:
                package = m_pkg.group(1)
                installed_version = installed_version or m_pkg.group(2)
                parsed_fix = m_pkg.group(3).strip()
                if parsed_fix.lower() != "no fix available":
                    fixed_version = fixed_version or parsed_fix
        package = package or "affected-package"
        installed_version = installed_version or "current"
        fixed_version_note = (
            fixed_version
            if fixed_version
            else "no upstream fix available yet (migrate to minimal/distroless base image)"
        )

        # CIS control number + node target file
        cis_control = str(meta.get("test_number") or "").strip()
        if not cis_control:
            m_cis = _RE_CIS_ID.match(finding.finding_id)
            cis_control = m_cis.group(1) if m_cis else "3.1.1"
        target_file = _CIS_TARGET_FILES.get(cis_control, "/var/lib/kubelet/kubeconfig")

        return {
            "workload_kind": workload_kind,
            "workload_name": workload_name,
            "namespace": namespace,
            "container_name": container_name,
            "current_image": current_image,
            "image_repo": image_repo,
            "pinned_image": pinned_image,
            "http_port": http_port,
            "writable_mounts": self._writable_mounts(image_repo, container),
            "writable_volumes": self._writable_volumes(image_repo, container),
            "patched_image": patched_image,
            "severity_upper": severity_upper,
            "fixable_count": fixable_count,
            "cves_summary": cves_summary,
            "vulnerability_id": vuln_id,
            "package": package,
            "installed_version": installed_version,
            "fixed_version_note": fixed_version_note,
            "cis_control": cis_control,
            "target_file": target_file,
        }

    @staticmethod
    def _live_container(meta: dict, name: str) -> dict:
        """Container tương ứng trong spec thật; {} khi engine không đọc được workload."""
        containers = (meta.get("workload_spec") or {}).get("containers") or []
        return next((c for c in containers if c.get("name") == name), {})

    @staticmethod
    def _missing_writable_paths(image_repo: str, container: dict) -> list[str]:
        """Đường dẫn cần ghi được khi rootfs chỉ đọc, bỏ những chỗ đã mount sẵn."""
        paths = [*_DEFAULT_WRITABLE_PATHS, *_IMAGE_WRITABLE_PATHS.get(image_repo.rsplit("/", 1)[-1], ())]
        mounted = {m.get("mountPath") for m in container.get("volumeMounts") or []}
        return [p for p in paths if p not in mounted]

    @classmethod
    def _writable_mounts(cls, image_repo: str, container: dict) -> str:
        paths = cls._missing_writable_paths(image_repo, container)
        return "[" + ", ".join(f"{{name: {_volume_name(p)}, mountPath: {p}}}" for p in paths) + "]"

    @classmethod
    def _writable_volumes(cls, image_repo: str, container: dict) -> str:
        paths = cls._missing_writable_paths(image_repo, container)
        return "[" + ", ".join(f"{{name: {_volume_name(p)}, emptyDir: {{}}}}" for p in paths) + "]"

    @classmethod
    def _select_template(cls, rule: Rule, finding: UnifiedComplianceFinding, ctx: dict[str, str]) -> str:
        """Chỉ hướng dẫn, không kèm bản vá, khi không có đủ dữ liệu để viết bản vá đúng."""
        if rule.rule_id == "SC-001" and not ctx["pinned_image"]:
            return "disallow-latest-tag-guidance.yaml"
        if rule.rule_id == "PC-003":
            container = cls._live_container(finding.raw_metadata or {}, ctx["container_name"])
            probes = [container.get("readinessProbe"), container.get("livenessProbe")]
            # Workload đã có đủ hai probe kiểu exec/tcpSocket: thường không nói HTTP (database,
            # cache). Đổi sang httpGet sẽ làm Pod bị kill, nên đề xuất ngoại lệ thay vì bản vá.
            if all(p and p.get("type") != "httpGet" for p in probes):
                return "require-probes-non-http-guidance.yaml"
        return rule.yaml_template

    @staticmethod
    def _strip_image_tag(image: str) -> str:
        """Lấy phần repository từ `registry:port/repo:tag@sha256:...`."""
        without_digest = image.split("@", 1)[0]
        last_slash = without_digest.rfind("/")
        last_colon = without_digest.rfind(":")
        if last_colon > last_slash:
            return without_digest[:last_colon]
        return without_digest

    @staticmethod
    def _customize_text(
        rule: Rule,
        finding: UnifiedComplianceFinding,
        ctx: dict[str, str],
    ) -> tuple[str, str]:
        """Làm rõ thông tin cụ thể cho CVE vulnerability (tránh gọi nhầm mức độ)."""
        if rule.rule_id == "SC-005":
            sev = finding.severity.value.upper()
            title = f"{sev} vulnerability {ctx['vulnerability_id']} in package '{ctx['package']}'"
            desc = (
                f"Upgrade package '{ctx['package']}' from '{ctx['installed_version']}' to "
                f"'{ctx['fixed_version_note']}' in image '{ctx['current_image']}' "
                f"(workload {ctx['workload_kind']}/{ctx['workload_name']}, container '{ctx['container_name']}'), "
                "then rebuild and deploy via CI."
            )
            return title, desc
        return rule.title, rule.fix_description

    def _render_template(self, template_filename: str, ctx: dict[str, str]) -> str:
        """Load và render YAML fix template bằng dữ liệu thật của workload."""
        template_path = TEMPLATES_DIR / template_filename
        try:
            raw = template_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            logger.warning("Template not found: %s", template_path)
            return f"# Template '{template_filename}' not found\n# Please check the templates/ directory"
        return Template(raw).safe_substitute(ctx)

    def get_coverage_stats(self) -> dict:
        """Thống kê coverage cho thực nghiệm."""
        return {
            "total_rules": len(RULES),
            "categories": {
                "workload_security": sum(1 for r in RULES.values() if r.rule_id.startswith("WS")),
                "supply_chain": sum(1 for r in RULES.values() if r.rule_id.startswith("SC")),
                "platform_config": sum(1 for r in RULES.values() if r.rule_id.startswith("PC")),
                "cluster_security": sum(1 for r in RULES.values() if r.rule_id.startswith("CS")),
            },
        }
