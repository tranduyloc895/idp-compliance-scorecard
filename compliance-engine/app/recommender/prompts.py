"""
Prompt templates cho AI Recommender.

2 strategies phục vụ thực nghiệm so sánh:
  1. basic:            Prompt đơn giản, không có context bổ sung
  2. context_enriched: Có CIS Benchmark + K8s security docs context

Cả 2 đều dùng cùng model và structured output.
Mục tiêu: Đánh giá impact của context quality lên recommendation accuracy.
"""

from __future__ import annotations

# Phiên bản của CONTEXT_ENRICHED_PROMPT_TEMPLATE. v1: thực nghiệm 2026-12-22.
# v2 (2026-12-25): thêm spec thật của workload và ràng buộc để bản vá áp được nguyên trạng.
# v3 (2026-12-25): thêm loại volume và cấm định nghĩa lại volume đang có. Chưa đo lại tỷ lệ áp dụng.
CONTEXT_ENRICHED_PROMPT_VERSION = 3

# ---------------------------------------------------------------------------
# Reference context excerpts — dùng trong context_enriched prompt
# Thống nhất hoàn toàn với `app/recommender/rules.py` (audit 5.4 mục 7):
#   - CIS Kubernetes Benchmark v1.8 (Section 1, 4, 5)
#   - CIS Amazon EKS Benchmark v1.2.0 (Section 3 — Worker Nodes, kube-bench v0.8.0)
#   - NSA/CISA Kubernetes Hardening Guide v1.2 (2022)
#   - NIST SP 800-190 Application Container Security Guide
# ---------------------------------------------------------------------------

CIS_BENCHMARK_CONTEXT = """
## CIS Kubernetes Benchmark v1.8 & CIS Amazon EKS Benchmark v1.2.0 — Verified Controls

### Section 5.2 (CIS K8s v1.8) — Pod Security Standards
- 5.2.6: Minimize the admission of containers with allowPrivilegeEscalation (HIGH)
  → Set container securityContext.allowPrivilegeEscalation: false
- 5.2.7: Minimize the admission of root containers (HIGH)
  → Set runAsNonRoot: true and non-zero runAsUser (e.g., 1000)
- 5.2.8: Minimize the admission of containers with the NET_RAW capability (HIGH)
  → Drop ALL capabilities; add back only strictly required capabilities
- 5.2.9: Minimize the admission of containers with added capabilities (HIGH)
  → Set securityContext.capabilities.drop: [ALL]

### Section 5.3–5.5 (CIS K8s v1.8) — Network, Secrets & Image Provenance
- 5.3.2: Ensure that all Namespaces have Network Policies defined (MEDIUM)
  → Default-deny NetworkPolicy + explicit DNS/ingress allow rules
- 5.4.1: Prefer using secrets as files over secrets as environment variables (MEDIUM)
  → Mount Secrets as volumes instead of env/envFrom (NOT related to image ':latest' tags)
- 5.5.1: Configure Image Provenance / pin image versions (HIGH; see also NIST SP 800-190 4.1)
  → Avoid ':latest'; pin immutable version tags or @sha256 digests and rebuild patched base images for CVEs

### CIS Amazon EKS Benchmark v1.2.0 — Section 3: Worker Nodes (kube-bench `--benchmark eks-1.2.0`)
NOTE: Kubelet and worker-node host checks CANNOT be fixed via workload Pod/Deployment YAML.
On Amazon EKS Managed Node Groups (AL2023), configure kubelet via `apiVersion: node.eks.aws/v1alpha1`,
`kind: NodeConfig` with settings nested strictly under `spec.kubelet.config` (for example:
`spec.kubelet.config.authentication.anonymous.enabled: false`, `spec.kubelet.config.authorization.mode: Webhook`,
`spec.kubelet.config.protectKernelDefaults: true`), passed in EC2 Launch Template user data (not applicable on Fargate / EKS Auto Mode).
- 3.1.1–3.1.4 (CIS K8s v1.8 4.1.1/4.1.2/4.1.9/4.1.10): kubeconfig & kubelet config permissions (644/600) and ownership (root:root)
- 3.2.1 (CIS K8s v1.8 4.2.1): Kubelet anonymous auth disabled (`authentication.anonymous.enabled: false`)
- 3.2.2 (CIS K8s v1.8 4.2.2): Kubelet authorization mode not AlwaysAllow (`authorization.mode: Webhook`)
- 3.2.3 (CIS K8s v1.8 4.2.3): Kubelet client CA file configured (`authentication.x509.clientCAFile`)
- 3.2.4 (CIS K8s v1.8 4.2.4): Kubelet read-only port disabled (`readOnlyPort: 0`)
- 3.2.6 (CIS K8s v1.8 4.2.6): Kubelet `protectKernelDefaults: true` (requires matching kernel sysctls first)
- 3.2.8 (CIS K8s v1.8 4.2.8): `--hostname-override` is required by Amazon EKS node registration (accepted EKS exception)
- 3.2.9–3.2.11: `eventRecordQPS`, `rotateCertificates: true`, `serverTLSBootstrap: true`
- 3.3.1: Prefer container-optimized OS (`BOTTLEROCKET_x86_64` or AL2023 EKS AMI)

### CIS K8s v1.8 1.2.1 — API Server Anonymous Authentication
- On self-managed clusters: `--anonymous-auth=false` on kube-apiserver.
- On Amazon EKS: control plane is AWS-managed (cannot edit flags); restrict cluster endpoint access and RBAC.
"""

NSA_CISA_CONTEXT = """
## NSA/CISA Kubernetes Hardening Guide (2022) — Key Points

### Container Hardening (p.20-25)
- Use non-root containers: Processes as root can escape container isolation
- Read-only filesystems: Prevent malware from persisting to disk
- Immutable infrastructure: Never run as root + read-only FS = gold standard
- Drop capabilities: Linux capabilities (like CAP_SYS_ADMIN) enable container escape

### Image Security (p.14-20)
- Pin image versions: :latest is unpredictable, can introduce breaking changes
- CVE patching: CRITICAL/HIGH CVEs must be patched within 7 days (HIGH) / 24h (CRITICAL)
- Use distroless images: Reduce attack surface by removing shell/package manager

### Network Security (p.26-30)
- Default deny: Implement NetworkPolicy with default-deny first
- Zero-trust networking: Only allow explicitly required communication paths
- Service account tokens: Disable auto-mounting unless required
"""

K8S_SECURITY_DOCS = """
## Kubernetes Security Documentation — Key References

### Pod Security Admission (PSA) Standards
- Privileged: No restrictions (for system pods only)
- Baseline: Prevents known privilege escalation (runAsNonRoot recommended)
- Restricted: Hardened policy (drop ALL, readOnlyRootFilesystem, runAsNonRoot required)

### SecurityContext Fields
- runAsNonRoot: true → Kubernetes validates UID != 0 before starting container
- runAsUser: <uid> → Numeric UID (>0) for container process
- readOnlyRootFilesystem: true → Container can't write to / filesystem
- allowPrivilegeEscalation: false → Prevents setuid/setgid execution
- capabilities.drop: [ALL] → Removes all POSIX capabilities from container

### Resource Quotas
- Without limits: OOMKilled events, CPU throttling, noisy neighbor problems
- Recommended pattern: requests = 1/4 of limits for autoscaling headroom
"""

# ---------------------------------------------------------------------------
# Prompt Templates
# ---------------------------------------------------------------------------

BASIC_PROMPT_TEMPLATE = """\
You are a Kubernetes security engineer. Analyze this compliance violation and provide a fix.

## Violation Details
- Finding ID: {finding_id}
- Resource: {resource_kind}/{resource_name} in namespace '{namespace}'
- Policy/Check: {title}
- Severity: {severity}
- Source: {source}
- Description: {description}

## Task
Provide a specific, actionable fix for this violation.

Respond with valid JSON exactly matching this schema:
{response_schema}
"""

CONTEXT_ENRICHED_PROMPT_TEMPLATE = """\
You are a Kubernetes security expert specializing in CIS Benchmarks, NSA/CISA hardening, \
and production Amazon EKS security. Analyze this compliance violation using the real \
workload metadata and reference context to give a precise, directly applicable fix.

## Violation Details
- Finding ID: {finding_id}
- Resource: {resource_kind}/{resource_name} in namespace '{namespace}'
- Policy/Check: {title}
- Severity: {severity}
- Source: {source}
- Description: {description}

## Real Workload & Scanner Context
{workload_context}

---

## Reference Context

### CIS Kubernetes Benchmark v1.8 & CIS Amazon EKS Benchmark v1.2.0
{cis_benchmark_excerpt}

### NSA/CISA Kubernetes Hardening Guide v1.2
{nsa_cisa_excerpt}

### Kubernetes Security Documentation
{k8s_security_docs}

---

## Instructions
1. Identify the exact root cause of this violation and its security impact on this specific target.
2. Provide valid YAML in `yaml_fix` (2-space indentation only, never tab characters) that resolves ONLY this violation using the REAL workload name, namespace and container name from the context above (never use placeholders like YOUR_DEPLOYMENT_NAME, my-app, or <tag>).
3. Scope rules:
   - For Kyverno workload policy findings: `yaml_fix` is applied unchanged to the live object as a strategic merge patch.
     - Include only apiVersion, kind, metadata.name, metadata.namespace and the fields that must change. Address the container by its exact name.
     - NEVER include `spec.selector` (immutable) or `spec.replicas`, and never change the value of an existing label.
     - Include `image` only when the finding is about the image. NEVER invent a tag or digest: for a mutable tag use `<repository>@<digest of the running image>` when that digest is given above.
     - The container must still start and stay healthy. Check the live workload spec: use the real containerPort, keep working settings, mount emptyDir on paths the image writes to when the root filesystem becomes read-only, and add only the minimal companion settings the image needs to run under the new restriction. State those companion settings in `root_cause`.
     - NEVER redefine an existing volume or put another volume on an existing mountPath: that can detach persistent data. Every volume you add needs a new name and a new mountPath.
     - A probe has exactly one handler: when replacing one, set the old handler to null. Do not point httpGet at a service that does not speak HTTP.
     - If no configuration change can satisfy the policy without breaking this workload, or a required value is unknown, make `yaml_fix` contain only YAML comments that state what is missing and what to do instead (for example a policy exception or a different image).
     - Do not bundle unrelated changes (for example, do not add runAsNonRoot to a privilege-escalation-only fix).
   - For Trivy image or CVE findings: explain upgrading the affected package or base image in the Dockerfile + CI rebuild. Do not present an unverified image tag as existing: write the image update YAML with the current image and a comment naming what CI must build.
   - For kube-bench worker-node / kubelet / control-plane findings: NEVER emit a workload Pod/Deployment YAML. Instead output an Amazon EKS AL2023 `NodeConfig` (`apiVersion: node.eks.aws/v1alpha1`, `kind: NodeConfig`) or node/cluster remediation YAML and clearly state when it does not apply (e.g., AWS Fargate, EKS Auto Mode, or AWS-managed EKS control plane).
4. List accurate CIS Benchmark control numbers matching CIS Kubernetes Benchmark v1.8 / CIS Amazon EKS Benchmark v1.2.0 (leave empty if no CIS control directly applies — do NOT misattribute CIS 5.4.1 to image tags).
5. Assess urgency based on exploitability and impact.

Respond with valid JSON exactly matching this schema:
{response_schema}
"""


def build_basic_prompt(
    finding_id: str,
    resource_kind: str,
    resource_name: str,
    namespace: str,
    title: str,
    severity: str,
    source: str,
    description: str,
    response_schema: str,
) -> str:
    """Build basic prompt — no extra context."""
    return BASIC_PROMPT_TEMPLATE.format(
        finding_id=finding_id,
        resource_kind=resource_kind,
        resource_name=resource_name,
        namespace=namespace or "cluster-wide",
        title=title,
        severity=severity,
        source=source,
        description=description,
        response_schema=response_schema,
    )


def build_context_enriched_prompt(
    finding_id: str,
    resource_kind: str,
    resource_name: str,
    namespace: str,
    title: str,
    severity: str,
    source: str,
    description: str,
    response_schema: str,
    workload_context: str = "No additional scanner metadata provided.",
) -> str:
    """Build context-enriched prompt với workload metadata + CIS/NSA/EKS security context."""
    return CONTEXT_ENRICHED_PROMPT_TEMPLATE.format(
        finding_id=finding_id,
        resource_kind=resource_kind,
        resource_name=resource_name,
        namespace=namespace or "cluster-wide",
        title=title,
        severity=severity,
        source=source,
        description=description,
        workload_context=workload_context or "No additional scanner metadata provided.",
        cis_benchmark_excerpt=CIS_BENCHMARK_CONTEXT,
        nsa_cisa_excerpt=NSA_CISA_CONTEXT,
        k8s_security_docs=K8S_SECURITY_DOCS,
        response_schema=response_schema,
    )


# ---------------------------------------------------------------------------
# Part 2: AI Summary Prompt Templates
# ---------------------------------------------------------------------------

EXECUTIVE_SUMMARY_PROMPT = """\
You are a Kubernetes security expert reviewing a cluster-wide compliance scan report for a production cluster.

## Scan Results (Cluster-Wide)
- Scan ID: {scan_id} (scope: cluster)
- Data Validity & Coverage: {coverage_line}
- Overall Score: {score_line}
- Domain Scores:
{domain_scores}
- Total Check Findings: {total_findings} | Failed Checks: {total_failed_checks} (Critical: {critical}, High: {high}, Medium: {medium}, Low: {low})
{cve_note}
## Failing Policy/Check Groups (ordered Critical -> High -> Medium -> Low)
{findings_summary}

Provide a security executive summary as a JSON response with:
1. overall_assessment: Security posture analysis (2-3 sentences, actionable; if valid=false, explicitly mention that scan data coverage is incomplete)
2. risk_level: "critical" | "high" | "moderate" | "low"
3. top_priorities: Top 3 fixes (max 3 items) each with finding_id (MUST be copied verbatim from the list above), title, severity (lowercase: "critical" | "high" | "medium" | "low"), fix_summary (1-line), estimated_effort
4. remediation_phases: Three phases — immediate (CRITICAL, fix today), this_sprint (HIGH, fix this week), backlog (MEDIUM/LOW, schedule)
   Each phase: phase, description, finding_ids (ONLY finding_id values present in the list above), total_estimated_effort

Response schema:
{response_schema}
"""

REMEDIATION_PLAN_PROMPT = """\
You are a Kubernetes security expert creating a prioritized remediation plan for a cluster-wide Kubernetes compliance scan.

## Scan Context
- Scan ID: {scan_id} (scope: cluster)
- Data Validity & Coverage: {coverage_line}

## Failing Policy/Check Groups to Fix (ordered Critical -> High -> Medium -> Low)
{violations_detail}

Create a prioritized remediation plan. Organize by urgency:
- Phase 1 (immediate): CRITICAL severity — fix today, actively exploitable
- Phase 2 (this_sprint): HIGH severity — fix this sprint, exploit likely
- Phase 3 (backlog): MEDIUM/LOW severity — schedule improvement

For each phase provide:
- phase: "immediate" | "this_sprint" | "backlog"
- description: brief phase description
- finding_ids: list of finding IDs in this phase (MUST ONLY use finding_id values from the list above)
- total_estimated_effort: aggregated effort estimate for the phase

Response schema:
{response_schema}
"""


def build_executive_summary_prompt(
    overall_score: float | None,
    classification: str,
    domain_scores: str,
    total_findings: int,
    critical: int,
    high: int,
    medium: int,
    low: int,
    findings_summary: str,
    response_schema: str,
    *,
    scan_id: int | None = None,
    valid: bool = True,
    coverage: float = 1.0,
    bad_sources: list[str] | None = None,
    total_failed_checks: int | None = None,
    supplementary_cve_count: int = 0,
) -> str:
    """Build executive summary prompt (handling valid=false like /scores and recording coverage)."""
    cov_pct = round(max(0.0, min(1.0, coverage)) * 100)
    if valid and overall_score is not None:
        coverage_line = f"valid=true, coverage={cov_pct}% ({coverage:.2f})"
        score_line = f"{round(overall_score, 1)}/100 ({classification})"
    else:
        missing_str = f"; missing/error sources: {', '.join(bad_sources)}" if bad_sources else ""
        partial_note = (
            f"partial domain-only value={round(overall_score, 1)} — NOT a valid cluster score"
            if overall_score is not None
            else "no domain data available"
        )
        coverage_line = f"valid=false, coverage={cov_pct}% ({coverage:.2f}) — INCOMPLETE SCAN DATA{missing_str}"
        score_line = f"INVALID / INCOMPLETE ({partial_note})"

    failed_total = total_failed_checks if total_failed_checks is not None else (critical + high + medium + low)
    cve_note = (
        f"- Supplementary Trivy CVE detail records (not counted in check totals above): {supplementary_cve_count}\n"
        if supplementary_cve_count > 0
        else ""
    )
    return EXECUTIVE_SUMMARY_PROMPT.format(
        scan_id=scan_id if scan_id is not None else "unknown",
        coverage_line=coverage_line,
        score_line=score_line,
        domain_scores=domain_scores,
        total_findings=total_findings,
        total_failed_checks=failed_total,
        critical=critical,
        high=high,
        medium=medium,
        low=low,
        cve_note=cve_note,
        findings_summary=findings_summary or "- (No failed check findings)",
        response_schema=response_schema,
    )


def build_remediation_plan_prompt(
    violations_detail: str,
    response_schema: str,
    *,
    scan_id: int | None = None,
    valid: bool = True,
    coverage: float = 1.0,
) -> str:
    """Build remediation plan prompt."""
    cov_pct = round(max(0.0, min(1.0, coverage)) * 100)
    coverage_line = (
        f"valid=true, coverage={cov_pct}% ({coverage:.2f})"
        if valid
        else f"valid=false, coverage={cov_pct}% ({coverage:.2f}) — INCOMPLETE SCAN DATA"
    )
    return REMEDIATION_PLAN_PROMPT.format(
        scan_id=scan_id if scan_id is not None else "unknown",
        coverage_line=coverage_line,
        violations_detail=violations_detail or "- (No failed check findings)",
        response_schema=response_schema,
    )

