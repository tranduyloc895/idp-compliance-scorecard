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
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.models.ai_summary import AISummary, RemediationPlan
from app.models.finding import UnifiedComplianceFinding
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

    return "\n".join(lines) if lines else "No additional scanner metadata provided."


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
    ) -> AISummary:
        """
        Generate AI executive summary từ toàn bộ findings + score.
        """
        failed = [f for f in findings if f.status.value == "fail"][:10]
        findings_summary = "\n".join(
            f"- [{f.severity.value.upper()}] {f.finding_id}: {f.title} ({f.source})"
            for f in failed
        )

        domain_scores_text = "\n".join(
            (
                f"  - {d.domain.value}: {d.score:.1f}/100 (weight: {d.weight*100:.0f}%)"
                if d.score is not None
                else f"  - {d.domain.value}: no data ({d.status.value}) (weight: {d.weight*100:.0f}%)"
            )
            for d in score_result.domains
        )

        sev_counts: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for f in failed:
            sv = f.severity.value
            if sv in sev_counts:
                sev_counts[sv] += 1

        response_schema = json.dumps(AISummary.model_json_schema(), indent=2)

        prompt = build_executive_summary_prompt(
            overall_score=score_result.overall_score,
            classification=score_result.classification.value if score_result.classification else "unknown",
            domain_scores=domain_scores_text,
            total_findings=len(findings),
            critical=sev_counts["critical"],
            high=sev_counts["high"],
            medium=sev_counts["medium"],
            low=sev_counts["low"],
            findings_summary=findings_summary,
            response_schema=response_schema,
        )

        start_time = time.perf_counter()
        try:
            response = await self._call_gemini_with_schema(prompt, AISummary)
            latency_ms = (time.perf_counter() - start_time) * 1000
            input_tokens, output_tokens = extract_usage_tokens(response)
            cost_usd = estimate_cost_usd(self.model, input_tokens, output_tokens)

            summary = AISummary.model_validate_json(response.text)
            summary.latency_ms = round(latency_ms, 2)
            summary.model = self.model
            summary.input_tokens = input_tokens
            summary.output_tokens = output_tokens
            summary.estimated_cost_usd = cost_usd

            logger.info(
                "AI summary generated: risk=%s latency=%.1fms tokens=%d/%d cost=$%.6f findings=%d",
                summary.risk_level,
                latency_ms,
                input_tokens,
                output_tokens,
                cost_usd,
                len(findings),
            )
            return summary

        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
            logger.error("AI summary generation failed: error=%s latency=%.1fms", e, latency_ms)
            raise

    async def generate_remediation_plan(
        self,
        findings: list[UnifiedComplianceFinding],
    ) -> RemediationPlan:
        """Generate prioritized remediation plan từ findings."""
        failed = [f for f in findings if f.status.value == "fail"]
        violations_detail = "\n".join(
            f"- [{f.severity.value.upper()}] {f.finding_id}: {f.title}\n"
            f"  Resource: {f.resource.kind}/{f.resource.name} | Source: {f.source}\n"
            f"  Description: {f.description[:200]}"
            for f in failed[:20]
        )

        response_schema = json.dumps(RemediationPlan.model_json_schema(), indent=2)
        prompt = build_remediation_plan_prompt(
            violations_detail=violations_detail,
            response_schema=response_schema,
        )

        start_time = time.perf_counter()
        try:
            response = await self._call_gemini_with_schema(prompt, RemediationPlan)
            latency_ms = (time.perf_counter() - start_time) * 1000
            input_tokens, output_tokens = extract_usage_tokens(response)
            cost_usd = estimate_cost_usd(self.model, input_tokens, output_tokens)

            plan = RemediationPlan.model_validate_json(response.text)
            plan.total_findings = len(failed)
            plan.latency_ms = round(latency_ms, 2)
            plan.model = self.model
            plan.input_tokens = input_tokens
            plan.output_tokens = output_tokens
            plan.estimated_cost_usd = cost_usd

            logger.info(
                "Remediation plan generated: phases=%d findings=%d latency=%.1fms tokens=%d/%d",
                len(plan.phases),
                len(failed),
                latency_ms,
                input_tokens,
                output_tokens,
            )
            return plan

        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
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
