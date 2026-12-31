"""
AI Recommender — Gemini API với structured output (JSON mode).

Dùng google-genai SDK (v1.0+) với native JSON response mode.
Hỗ trợ 2 prompt strategies cho thực nghiệm so sánh:
  - basic:            chỉ gửi thông tin finding cơ bản
  - context_enriched: bổ sung workload metadata thật + CIS v1.8 / CIS EKS v1.2.0 / NSA v1.2

Đo và ghi nhận latency_ms, input_tokens, output_tokens (gồm thinking tokens)
và estimated_cost_usd cho thực nghiệm khóa luận.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Literal

import yaml
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.metrics import record_ai_call
from app.models.ai_summary import AISummary, PriorityFix, RemediationPhase, RemediationPlan
from app.models.finding import FindingStatus, FindingType, UnifiedComplianceFinding
from app.models.recommendation import AIRecommendation
from app.recommender.prompts import (
    build_basic_prompt,
    build_context_enriched_prompt,
    build_executive_summary_prompt,
    build_remediation_plan_prompt,
)

logger = logging.getLogger(__name__)

# Đơn giá chuẩn Pay-as-you-go (USD / 1M tokens: input, output incl. thinking) — ai.google.dev (12/2026)
MODEL_PRICING_USD_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-2.5-flash": (0.30, 2.50),  # auto-routed -> gemini-3.5-flash-lite từ 2026-12-01
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-3.8-flash": (0.75, 3.75),
}
DEFAULT_PRICING_USD_PER_1M: tuple[float, float] = (0.30, 2.50)

_TRANSIENT_MARKERS = ("429", "503", "resource_exhausted", "unavailable", "rate limit", "overloaded")
_RE_RETRY_DELAY = re.compile(r"(?:retryDelay['\"]?\s*[:=]\s*['\"]?|retry in\s+)(\d+(?:\.\d+)?)s", re.IGNORECASE)


def parse_retry_delay_seconds(error_msg: str, default_delay: float, max_delay: float = 65.0) -> float:
    """Trích thời gian chờ từ lỗi 429 của Google (`retryDelay: '29s'` / `retry in 29.5s`)."""
    m = _RE_RETRY_DELAY.search(error_msg)
    if not m:
        return default_delay
    server_delay = float(m.group(1)) + 1.0  # +1s buffer tránh đụng lại đúng ranh giới phút
    return min(max(server_delay, default_delay), max_delay)


def extract_usage_tokens(response: object) -> tuple[int, int]:
    """
    Trích `(input_tokens, output_tokens)` từ `GenerateContentResponse.usage_metadata`.

    Trên Gemini Flash/Flash-Lite, `thoughts_token_count` được tính theo đơn giá
    output token nên được cộng vào `output_tokens` để chi phí phản ánh đúng billing.
    """
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return 0, 0

    input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
    candidates_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
    thoughts_tokens = int(getattr(usage, "thoughts_token_count", 0) or 0)
    output_tokens = candidates_tokens + thoughts_tokens

    if output_tokens == 0:
        total_tokens = int(getattr(usage, "total_token_count", 0) or 0)
        if total_tokens > input_tokens:
            output_tokens = total_tokens - input_tokens

    return max(0, input_tokens), max(0, output_tokens)


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Tính chi phí ước tính (USD) cho 1 lần gọi Gemini."""
    normalized = model.removeprefix("models/").strip().lower()
    in_price, out_price = MODEL_PRICING_USD_PER_1M.get(normalized, DEFAULT_PRICING_USD_PER_1M)
    cost = (max(0, input_tokens) * in_price + max(0, output_tokens) * out_price) / 1_000_000.0
    return round(cost, 8)


def _format_workload_context(finding: UnifiedComplianceFinding) -> str:
    """Chuyển workload + raw_metadata thật thành khối ngữ cảnh cho context_enriched prompt."""
    lines: list[str] = []
    if finding.workload_kind and finding.workload_name:
        lines.append(f"- Owning Workload: {finding.workload_kind}/{finding.workload_name}")
    lines.append(f"- Finding Type: {finding.finding_type.value}")

    meta = finding.raw_metadata or {}
    field_labels = (
        ("container_name", "Container Name"),
        ("image", "Container Image"),
        ("image_digest", "Digest Of The Running Image"),
        ("policy", "Kyverno Policy"),
        ("rule", "Kyverno Rule"),
        ("check_level", "Trivy Image Check Level"),
        ("fixable_count", "Fixable CVE Count"),
        ("vulnerability_id", "CVE ID"),
        ("package", "Affected Package"),
        ("installed_version", "Installed Version"),
        ("fixed_version", "Fixed Version"),
        ("score", "CVSS v3 Score"),
        ("severity_source", "Severity Source"),
        ("test_number", "CIS Benchmark Control"),
        ("actual_value", "Observed Value"),
    )
    for key, label in field_labels:
        val = meta.get(key)
        if val not in (None, "", []):
            lines.append(f"- {label}: {val}")

    vuln_ids = meta.get("vulnerability_ids")
    if isinstance(vuln_ids, list) and vuln_ids:
        shown = ", ".join(str(x) for x in vuln_ids[:8])
        if len(vuln_ids) > 8:
            shown += f" (+{len(vuln_ids) - 8} more)"
        lines.append(f"- Failing CVEs: {shown}")

    remediation = meta.get("remediation")
    if isinstance(remediation, str) and remediation.strip():
        lines.append(f"- Scanner Remediation Hint: {remediation.strip()[:400]}")

    spec = meta.get("workload_spec")
    if isinstance(spec, dict) and spec:
        lines.append("- Live Workload Spec (read from the cluster, env and commands omitted):")
        lines.append(json.dumps(spec, indent=1, ensure_ascii=False))

    return "\n".join(lines) if lines else "No additional scanner metadata provided."


def _pod_specs(yaml_fix: str) -> Iterator[dict]:
    """Pod spec trong từng document của bản vá, kể cả mảnh YAML bắt đầu ở cấp pod spec."""
    for doc in yaml.safe_load_all(yaml_fix):
        if not isinstance(doc, dict):
            continue
        spec = doc.get("spec") if isinstance(doc.get("spec"), dict) else doc
        template = spec.get("template")
        if isinstance(template, dict):
            spec = template.get("spec")
        if isinstance(spec, dict):
            yield spec


def find_data_volume_conflict(yaml_fix: str, workload_spec: dict | None) -> str | None:
    """
    Lý do nếu bản vá có thể tách dữ liệu đang có khỏi Pod, ngược lại None.

    Hai trường hợp: định nghĩa lại volume đang có bằng nguồn khác, hoặc mount một volume
    khác lên mountPath đang dùng. Trường hợp sau được API chấp nhận nên phải chặn ở đây.
    """
    live = workload_spec or {}
    volumes = {v["name"]: v for v in live.get("volumes") or [] if isinstance(v, dict) and v.get("name")}
    mounts = {
        (c.get("name"), m.get("mountPath")): m.get("name")
        for c in live.get("containers") or []
        for m in c.get("volumeMounts") or []
    }
    try:
        for spec in _pod_specs(yaml_fix):
            for v in spec.get("volumes") or []:
                old = volumes.get(v.get("name"))
                source = next((k for k in v if k != "name"), None)
                if not old or source is None:
                    continue
                claim = (v.get(source) or {}).get("claimName") if source == "persistentVolumeClaim" else None
                if source != old.get("type") or claim != old.get("claimName"):
                    return f"it redefines the existing volume '{v['name']}' ({old.get('type')}) as {source}"
            for c in spec.get("containers") or []:
                for m in c.get("volumeMounts") or []:
                    current = mounts.get((c.get("name"), m.get("mountPath")))
                    if current and m.get("name") != current:
                        return f"it replaces the volume '{current}' mounted at {m['mountPath']}"
    except (yaml.YAMLError, AttributeError, TypeError):
        return None  # YAML hỏng không áp được nên không gây mất dữ liệu
    return None


def withhold_patch(yaml_fix: str, reason: str) -> str:
    """Giữ bản vá để xem lại nhưng biến thành comment, không áp được bằng cách sao chép."""
    lines = [
        f"# PATCH WITHHELD: {reason}.",
        "# Applying it could detach persistent data. Keep the existing volumes and mounts,",
        "# and add any new writable path as a separate volume. Original suggestion:",
        "#",
    ]
    return "\n".join(lines + [f"# {line}".rstrip() for line in yaml_fix.splitlines()])


# ---------------------------------------------------------------------------
# Structured output schema (JSON mode) — Gemini native response schema
# ---------------------------------------------------------------------------


class AIRecommendationSchema(BaseModel):
    """
    Schema cho Gemini structured output.

    Gemini sinh JSON theo schema này rồi validate lần 2 bằng Pydantic.
    """

    root_cause: str = Field(
        ...,
        description="Root cause of the violation and its security impact",
    )
    yaml_fix: str = Field(
        ...,
        description=(
            "Drop-in YAML snippet that resolves the violation. Must be valid YAML "
            "using 2-space indentation only (never use tab characters)."
        ),
    )
    impact_if_unfixed: str = Field(
        ...,
        description="Security impact and risk if this violation is not fixed",
    )
    cis_references: list[str] = Field(
        default_factory=list,
        description='List of verified CIS Benchmark control numbers (e.g. ["5.2.7"] or ["3.2.1"])',
    )
    urgency: Literal["immediate", "soon", "low"] = Field(
        default="soon",
        description="Fix urgency: immediate (CRITICAL, actively exploitable), soon (HIGH, exploit likely), low (MEDIUM/LOW)",
    )
    confidence: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="AI confidence in the recommendation accuracy (0.0-1.0)",
    )


RESPONSE_SCHEMA_JSON = json.dumps(AIRecommendationSchema.model_json_schema(), indent=2)

_SEVERITY_RANK: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}
_RE_TRV_IMG_GROUP = re.compile(r"^(TRV-IMG-(?:CRITICAL|HIGH|MEDIUM))\b", re.IGNORECASE)
_RE_KYV_GROUP = re.compile(r"^(KYV-[a-z0-9-]+?)-(?:[0-9a-f]{8}|\d+)$", re.IGNORECASE)


class AISummaryGeminiSchema(BaseModel):
    """
    Schema gửi sang Gemini cho Executive Summary.
    Bỏ `generated_at` và `trend_prediction` — hai trường này do server tự tính (D2).
    """

    overall_assessment: str = Field(
        ...,
        description="2-3 sentence security posture narrative",
    )
    risk_level: Literal["critical", "high", "moderate", "low"] = Field(
        ...,
        description="Overall risk classification",
    )
    top_priorities: list[PriorityFix] = Field(
        default_factory=list,
        description="Top 3 priority fixes using finding_id from input and lowercase severity",
    )
    remediation_phases: list[RemediationPhase] = Field(
        default_factory=list,
        description="3-phase remediation roadmap referencing only input finding_ids",
    )


class RemediationPlanGeminiSchema(BaseModel):
    """Schema gửi sang Gemini cho Remediation Plan (bỏ `generated_at` — server tự điền)."""

    phases: list[RemediationPhase] = Field(
        default_factory=list,
        description="3-phase remediation roadmap referencing only input finding_ids",
    )
    total_estimated_effort: str = Field(
        ...,
        description="Total effort across all phases",
    )


def _policy_check_group_key(finding: UnifiedComplianceFinding) -> tuple[str, str]:
    """Khóa gộp các finding FAIL cùng một policy/check trên nhiều workload."""
    meta = finding.raw_metadata or {}
    src = finding.source.strip().lower()
    policy = meta.get("policy")
    if isinstance(policy, str) and policy.strip():
        return (src, f"policy:{policy.strip().lower()}")
    m_trv = _RE_TRV_IMG_GROUP.match(finding.finding_id)
    if m_trv:
        return ("trivy", m_trv.group(1).upper())
    m_kyv = _RE_KYV_GROUP.match(finding.finding_id)
    if m_kyv:
        return ("kyverno", m_kyv.group(1).lower())
    if src == "kube-bench":
        return ("kube-bench", finding.finding_id.strip().upper())
    return (src, finding.title.strip().lower())


def prepare_grouped_failed_checks(
    findings: list[UnifiedComplianceFinding],
    *,
    max_groups: int = 30,
) -> tuple[str, set[str], dict[str, int], int, int, int]:
    """
    Chuẩn bị đầu vào dùng chung cho AI Summary và Remediation Plan:
      - Chỉ đếm trên `finding_type=check` (khớp `/scores`), CVE (`vulnerability`) chỉ để tham khảo.
      - Xếp ổn định `Critical -> High -> Medium -> Low`.
      - Gộp các finding cùng policy/check thành 1 dòng kèm số workload bị ảnh hưởng,
        tên workload và namespace trên từng dòng để một policy lặp 87 lần không chiếm hết chỗ.
    """
    check_findings = [f for f in findings if f.finding_type == FindingType.CHECK]
    failed_checks = [f for f in check_findings if f.status == FindingStatus.FAIL]
    supplementary_cves = sum(
        1
        for f in findings
        if f.finding_type == FindingType.VULNERABILITY and f.status == FindingStatus.FAIL
    )

    sev_counts: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in failed_checks:
        sv = f.severity.value.strip().lower()
        if sv in sev_counts:
            sev_counts[sv] += 1

    # Python Timsort đảm bảo thứ tự ổn định trong cùng mức severity
    ordered_failed = sorted(
        failed_checks,
        key=lambda f: _SEVERITY_RANK.get(f.severity.value.strip().lower(), 99),
    )

    groups_order: list[tuple[str, str]] = []
    groups_map: dict[tuple[str, str], list[UnifiedComplianceFinding]] = {}
    for f in ordered_failed:
        gkey = _policy_check_group_key(f)
        if gkey not in groups_map:
            groups_order.append(gkey)
            groups_map[gkey] = []
        groups_map[gkey].append(f)

    shown_keys = groups_order[:max_groups]
    lines: list[str] = []
    allowed_finding_ids: set[str] = set()

    for gkey in shown_keys:
        members = groups_map[gkey]
        rep = members[0]
        unique_targets: list[str] = []
        seen_targets: set[str] = set()
        for m in members:
            allowed_finding_ids.add(m.finding_id)
            ns = m.resource.namespace or "cluster-wide"
            wl_kind = m.workload_kind or m.resource.kind
            wl_name = m.workload_name or m.resource.name
            target = f"{ns}/{wl_kind}/{wl_name}"
            if target not in seen_targets:
                seen_targets.add(target)
                unique_targets.append(target)

        affected_count = len(unique_targets)
        preview = ", ".join(unique_targets[:5])
        if affected_count > 5:
            preview += f" (+{affected_count - 5} more)"

        lines.append(
            f"- [{rep.severity.value.upper()}] {rep.finding_id}: {rep.title} "
            f"(source={rep.source}, affected_workloads={affected_count}: {preview})"
        )

    return (
        "\n".join(lines),
        allowed_finding_ids,
        sev_counts,
        len(check_findings),
        len(failed_checks),
        supplementary_cves,
    )


class AIRecommender:
    """
    Sinh AI recommendation dùng Gemini API.

    Features:
    - Structured output (native JSON mode)
    - 2 prompt strategies: basic vs context_enriched (kèm workload metadata thật)
    - Tracking latency, input/output tokens và chi phí ước tính
    - Retry backoff cho lỗi tạm thời 429/503
    - Health check chỉ đọc metadata model (0 token, có TTL cache)
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        max_retries: int = 5,
        retry_base_delay: float = 2.0,
        health_cache_ttl: float = 60.0,
    ) -> None:
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self._health_cache_ttl = health_cache_ttl
        self._health_cached_result: bool | None = None
        self._health_cached_at: float = 0.0
        logger.info("AIRecommender initialized: model=%s", model)

    async def recommend(
        self,
        finding: UnifiedComplianceFinding,
        strategy: Literal["basic", "context_enriched"] = "context_enriched",
    ) -> AIRecommendation:
        """
        Sinh AI recommendation cho finding.

        Args:
            finding: UnifiedComplianceFinding cần recommend
            strategy: "basic" hoặc "context_enriched" (cho thực nghiệm)

        Returns:
            AIRecommendation với structured output, latency và token/cost telemetry
        """
        prompt = self._build_prompt(finding, strategy)

        start_time = time.perf_counter()
        self._last_attempt_latency_ms: float | None = None
        try:
            response = await self._call_gemini(prompt)
            latency_ms = (
                self._last_attempt_latency_ms
                if self._last_attempt_latency_ms is not None
                else (time.perf_counter() - start_time) * 1000
            )
            input_tokens, output_tokens = extract_usage_tokens(response)
            cost_usd = estimate_cost_usd(self.model, input_tokens, output_tokens)

            rec_data = AIRecommendationSchema.model_validate_json(response.text)
            conflict = find_data_volume_conflict(
                rec_data.yaml_fix, (finding.raw_metadata or {}).get("workload_spec")
            )
            if conflict:
                logger.warning("AI patch withheld: finding=%s reason=%s", finding.finding_id, conflict)
                rec_data.yaml_fix = withhold_patch(rec_data.yaml_fix, conflict)

            result = AIRecommendation(
                finding_id=finding.finding_id,
                strategy_used=strategy,
                model=self.model,
                root_cause=rec_data.root_cause,
                yaml_fix=rec_data.yaml_fix,
                impact_if_unfixed=rec_data.impact_if_unfixed,
                cis_references=rec_data.cis_references,
                urgency=rec_data.urgency,
                confidence=rec_data.confidence,
                latency_ms=round(latency_ms, 2),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=cost_usd,
            )

            record_ai_call(
                strategy, "withheld" if conflict else "ok", latency_ms, input_tokens, output_tokens, cost_usd
            )
            logger.info(
                "AI recommendation generated: finding=%s strategy=%s latency=%.1fms tokens=%d/%d cost=$%.6f",
                finding.finding_id,
                strategy,
                latency_ms,
                input_tokens,
                output_tokens,
                cost_usd,
            )
            return result

        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
            record_ai_call(strategy, "error", latency_ms)
            logger.error(
                "AI recommendation failed: finding=%s strategy=%s error=%s latency=%.1fms",
                finding.finding_id,
                strategy,
                e,
                latency_ms,
            )
            raise

    async def recommend_both_strategies(
        self,
        finding: UnifiedComplianceFinding,
    ) -> dict[str, AIRecommendation]:
        """
        Sinh cả 2 strategies cho thực nghiệm so sánh.

        Returns:
            {"basic": AIRecommendation, "context_enriched": AIRecommendation}
        """
        basic_task = self.recommend(finding, "basic")
        enriched_task = self.recommend(finding, "context_enriched")

        results = await asyncio.gather(basic_task, enriched_task, return_exceptions=True)

        output: dict[str, AIRecommendation] = {}
        if not isinstance(results[0], Exception):
            output["basic"] = results[0]
        if not isinstance(results[1], Exception):
            output["context_enriched"] = results[1]

        return output

    def _build_prompt(
        self,
        finding: UnifiedComplianceFinding,
        strategy: str,
    ) -> str:
        """Build prompt theo strategy."""
        kwargs = dict(
            finding_id=finding.finding_id,
            resource_kind=finding.resource.kind,
            resource_name=finding.resource.name,
            namespace=finding.resource.namespace or "cluster-wide",
            title=finding.title,
            severity=finding.severity.value,
            source=finding.source,
            description=finding.description,
            response_schema=RESPONSE_SCHEMA_JSON,
        )

        if strategy == "basic":
            return build_basic_prompt(**kwargs)
        return build_context_enriched_prompt(
            **kwargs,
            workload_context=_format_workload_context(finding),
        )

    async def _run_with_retry(self, fn):
        """
        Chạy gọi SDK đồng bộ trong executor với backoff cho lỗi tạm thời 429/503.

        Tôn trọng `retryDelay` do Gemini trả về trong lỗi 429 (Free Tier 15 RPM),
        và lưu riêng latency của lượt gọi thành công (`_last_attempt_latency_ms`)
        để thời gian sleep chờ quota không làm méo số liệu latency suy luận.
        """
        loop = asyncio.get_running_loop()
        last_exc: Exception | None = None
        for attempt in range(max(1, self.max_retries)):
            t_attempt = time.perf_counter()
            try:
                resp = await loop.run_in_executor(None, fn)
                self._last_attempt_latency_ms = (time.perf_counter() - t_attempt) * 1000.0
                return resp
            except Exception as exc:
                last_exc = exc
                msg = str(exc)
                msg_lower = msg.lower()
                is_transient = any(marker in msg_lower for marker in _TRANSIENT_MARKERS)
                if not is_transient or attempt + 1 >= self.max_retries:
                    raise
                backoff = self.retry_base_delay * (2**attempt)
                delay = parse_retry_delay_seconds(msg, default_delay=backoff)
                logger.warning(
                    "Transient Gemini error (attempt %d/%d), retrying in %.1fs: %s",
                    attempt + 1,
                    self.max_retries,
                    delay,
                    exc,
                )
                await asyncio.sleep(delay)
        assert last_exc is not None
        raise last_exc

    async def _call_gemini(self, prompt: str) -> types.GenerateContentResponse:
        """Call Gemini API với JSON response mode."""
        return await self._run_with_retry(
            lambda: self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=AIRecommendationSchema,
                    temperature=0.1,
                    max_output_tokens=2048,
                ),
            )
        )

    # -------------------------------------------------------------------------
    # Part 2: Batch / Summary / Remediation methods
    # -------------------------------------------------------------------------

    async def generate_summary(
        self,
        findings: list[UnifiedComplianceFinding],
        score_result,  # ScoreResult — avoid circular import
        *,
        trend_prediction: Literal["improving", "stable", "declining"] | None = None,
    ) -> AISummary:
        """
        Generate AI executive summary cho scan toàn cụm (`scope=cluster`).
        """
        (
            findings_summary,
            allowed_finding_ids,
            sev_counts,
            total_check_findings,
            total_failed_checks,
            supplementary_cves,
        ) = prepare_grouped_failed_checks(findings)

        domain_scores_text = "\n".join(
            (
                f"  - {d.domain.value}: {d.score:.1f}/100 (weight: {d.weight*100:.0f}%)"
                if d.score is not None
                else f"  - {d.domain.value}: no data ({d.status.value}) (weight: {d.weight*100:.0f}%)"
            )
            for d in score_result.domains
        )

        scan_id = getattr(score_result, "scan_id", None)
        is_valid = bool(getattr(score_result, "valid", True))
        raw_cov = getattr(score_result, "coverage", None)
        coverage = float(raw_cov) if raw_cov is not None else 1.0
        bad_sources = [
            f"{src} ({getattr(st, 'value', st)})"
            for src, st in (getattr(score_result, "sources", None) or {}).items()
            if getattr(st, "value", st) != "ok"
        ]

        response_schema = json.dumps(AISummaryGeminiSchema.model_json_schema(), indent=2)

        prompt = build_executive_summary_prompt(
            overall_score=score_result.overall_score,
            classification=score_result.classification.value if score_result.classification else "unknown",
            domain_scores=domain_scores_text,
            total_findings=total_check_findings,
            critical=sev_counts["critical"],
            high=sev_counts["high"],
            medium=sev_counts["medium"],
            low=sev_counts["low"],
            findings_summary=findings_summary,
            response_schema=response_schema,
            scan_id=scan_id,
            valid=is_valid,
            coverage=coverage,
            bad_sources=bad_sources,
            total_failed_checks=total_failed_checks,
            supplementary_cve_count=supplementary_cves,
        )

        start_time = time.perf_counter()
        try:
            response = await self._call_gemini_with_schema(prompt, AISummaryGeminiSchema)
            latency_ms = (time.perf_counter() - start_time) * 1000
            input_tokens, output_tokens = extract_usage_tokens(response)
            cost_usd = estimate_cost_usd(self.model, input_tokens, output_tokens)

            parsed = AISummaryGeminiSchema.model_validate_json(response.text)

            dropped_ids = 0
            sanitized_priorities: list[PriorityFix] = []
            for p in parsed.top_priorities:
                if p.finding_id not in allowed_finding_ids:
                    dropped_ids += 1
                    continue
                sanitized_priorities.append(
                    p.model_copy(update={"severity": p.severity.strip().lower()})
                )

            sanitized_phases: list[RemediationPhase] = []
            for ph in parsed.remediation_phases:
                kept_fids = [fid for fid in ph.finding_ids if fid in allowed_finding_ids]
                dropped_ids += len(ph.finding_ids) - len(kept_fids)
                sanitized_phases.append(ph.model_copy(update={"finding_ids": kept_fids}))

            if dropped_ids > 0:
                logger.warning(
                    "AI summary dropped %d unknown finding_id(s) not present in scan input",
                    dropped_ids,
                )

            summary = AISummary(
                scan_id=scan_id,
                scope="cluster",
                valid=is_valid,
                coverage=coverage,
                overall_assessment=parsed.overall_assessment,
                risk_level=parsed.risk_level,
                top_priorities=sanitized_priorities,
                remediation_phases=sanitized_phases,
                trend_prediction=trend_prediction,
                generated_at=datetime.now(UTC),
                latency_ms=round(latency_ms, 2),
                model=self.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=cost_usd,
            )

            record_ai_call("summary", "ok", latency_ms, input_tokens, output_tokens, cost_usd)
            logger.info(
                "AI summary generated: scan_id=%s risk=%s latency=%.1fms tokens=%d/%d cost=$%.6f checks=%d",
                scan_id,
                summary.risk_level,
                latency_ms,
                input_tokens,
                output_tokens,
                cost_usd,
                total_check_findings,
            )
            return summary

        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
            record_ai_call("summary", "error", latency_ms)
            logger.error("AI summary generation failed: error=%s latency=%.1fms", e, latency_ms)
            raise

    async def generate_remediation_plan(
        self,
        findings: list[UnifiedComplianceFinding],
        *,
        score_result=None,
    ) -> RemediationPlan:
        """Generate prioritized remediation plan cho scan toàn cụm (`scope=cluster`)."""
        (
            violations_detail,
            allowed_finding_ids,
            _sev_counts,
            _total_check_findings,
            total_failed_checks,
            _supplementary_cves,
        ) = prepare_grouped_failed_checks(findings)

        scan_id = getattr(score_result, "scan_id", None) if score_result is not None else None
        is_valid = bool(getattr(score_result, "valid", True)) if score_result is not None else True
        raw_cov = getattr(score_result, "coverage", None) if score_result is not None else None
        coverage = float(raw_cov) if raw_cov is not None else 1.0

        response_schema = json.dumps(RemediationPlanGeminiSchema.model_json_schema(), indent=2)
        prompt = build_remediation_plan_prompt(
            violations_detail=violations_detail,
            response_schema=response_schema,
            scan_id=scan_id,
            valid=is_valid,
            coverage=coverage,
        )

        start_time = time.perf_counter()
        try:
            response = await self._call_gemini_with_schema(prompt, RemediationPlanGeminiSchema)
            latency_ms = (time.perf_counter() - start_time) * 1000
            input_tokens, output_tokens = extract_usage_tokens(response)
            cost_usd = estimate_cost_usd(self.model, input_tokens, output_tokens)

            parsed = RemediationPlanGeminiSchema.model_validate_json(response.text)

            dropped_ids = 0
            sanitized_phases: list[RemediationPhase] = []
            for ph in parsed.phases:
                kept_fids = [fid for fid in ph.finding_ids if fid in allowed_finding_ids]
                dropped_ids += len(ph.finding_ids) - len(kept_fids)
                sanitized_phases.append(ph.model_copy(update={"finding_ids": kept_fids}))

            if dropped_ids > 0:
                logger.warning(
                    "Remediation plan dropped %d unknown finding_id(s) not present in scan input",
                    dropped_ids,
                )

            plan = RemediationPlan(
                scan_id=scan_id,
                scope="cluster",
                valid=is_valid,
                coverage=coverage,
                phases=sanitized_phases,
                total_findings=total_failed_checks,
                total_estimated_effort=parsed.total_estimated_effort,
                generated_at=datetime.now(UTC),
                latency_ms=round(latency_ms, 2),
                model=self.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=cost_usd,
            )

            record_ai_call("remediation_plan", "ok", latency_ms, input_tokens, output_tokens, cost_usd)
            logger.info(
                "Remediation plan generated: scan_id=%s phases=%d failed_checks=%d latency=%.1fms tokens=%d/%d",
                scan_id,
                len(plan.phases),
                total_failed_checks,
                latency_ms,
                input_tokens,
                output_tokens,
            )
            return plan

        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
            record_ai_call("remediation_plan", "error", latency_ms)
            logger.error("Remediation plan generation failed: error=%s latency=%.1fms", e, latency_ms)
            raise

    async def _call_gemini_with_schema(
        self,
        prompt: str,
        schema,
    ):
        """Call Gemini API với arbitrary response schema."""
        return await self._run_with_retry(
            lambda: self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.2,
                    max_output_tokens=4096,
                ),
            )
        )

    async def health_check(self, *, force: bool = False) -> bool:
        """
        Kiểm tra cấu hình & kết nối Gemini API KHÔNG gọi generation (0 token, $0).

        Chỉ gọi `models.get(model=self.model)` (metadata-only) và cache trong bộ nhớ
        (`health_cache_ttl` giây) để kubelet readiness/liveness probe không gửi
        traffic lặp lại và không bao giờ lẫn vào lưu lượng thực nghiệm (audit 5.4).
        """
        now = time.monotonic()
        if not force and self._health_cached_result is not None:
            ttl = self._health_cache_ttl if self._health_cached_result else min(15.0, self._health_cache_ttl)
            if (now - self._health_cached_at) < ttl:
                return self._health_cached_result

        try:
            loop = asyncio.get_running_loop()
            model_info = await loop.run_in_executor(
                None,
                lambda: self.client.models.get(model=self.model),
            )
            ok = model_info is not None
        except Exception as e:
            logger.warning("Gemini metadata health check failed: %s", e)
            ok = False

        self._health_cached_result = ok
        self._health_cached_at = now
        return ok
