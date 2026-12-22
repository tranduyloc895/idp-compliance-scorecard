#!/usr/bin/env python3
"""
Offline AI Recommender Rubric Runner & Blind-Scoring Utility.

Chạy thực nghiệm so sánh 3 phương án:
  1. rule_based          (RuleBasedRecommender — local, $0)
  2. ai_basic            (AIRecommender strategy="basic")
  3. ai_context_enriched (AIRecommender strategy="context_enriched")

Sinh đầy đủ artefact cho cả 2 tầng đánh giá (xem `docs/experiments/ai-rubric.md`):
  - results.csv                 Mọi lượt chạy (latency, token, chi phí, kiểm tra Tầng 1, lỗi)
  - raw_outputs.json            Đầy đủ đầu ra thô để tra cứu/kiểm chứng
  - summary.json & summary.md   Bảng tổng hợp Tầng 1 (coverage, YAML valid, latency p50/p95, $/1,000 lượt)
  - blind_sheet.md              Bảng mù lượt 1 (Option A/B/C xáo ngẫu nhiên, ẩn nguồn)
  - blind_scores_template.csv   Mẫu CSV để người chấm điền accuracy/applicability/specificity (1-5)
  - blind_key.json              Khóa giải mã blind_sheet (chỉ dùng sau khi chấm xong)

Giải mã bảng chấm tay:
  python compliance-engine/scripts/run_ai_rubric.py \
      --decode-scores <filled.csv> --key <blind_key.json> --out-dir <out>
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import os
import random
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import yaml

# Cho phép chạy trực tiếp từ root repo hoặc từ compliance-engine/
_SCRIPT_DIR = Path(__file__).resolve().parent
_ENGINE_ROOT = _SCRIPT_DIR.parent
_REPO_ROOT = _ENGINE_ROOT.parent
if str(_ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(_ENGINE_ROOT))

from app.models.finding import (  # noqa: E402
    ComplianceCategory,
    FindingStatus,
    FindingType,
    K8sResource,
    Severity,
    UnifiedComplianceFinding,
)
from app.recommender.ai_recommender import AIRecommender  # noqa: E402
from app.recommender.rules import RuleBasedRecommender  # noqa: E402

_PLACEHOLDER_PATTERNS = (
    re.compile(r"\bYOUR_[A-Z0-9_]+\b"),
    re.compile(r"\bCHANGE" + r"_ME\b"),
    re.compile(r"\bMY_PLATFORM\b"),
    re.compile(r"\$\{[a-zA-Z0-9_]+\}"),
    re.compile(r"<your-[a-z0-9_-]+>", re.IGNORECASE),
)

_RESULT_CSV_FIELDS: tuple[str, ...] = (
    "sample_id",
    "group",
    "finding_id",
    "source",
    "severity",
    "approach",
    "run",
    "model",
    "rule_id",
    "available",
    "json_valid",
    "yaml_valid",
    "no_placeholders",
    "scope_correct",
    "auto_pass",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "estimated_cost_usd",
    "urgency",
    "confidence",
    "error",
)


def load_api_key(repo_root: Path = _REPO_ROOT) -> str:
    """Đọc GEMINI_API_KEY từ biến môi trường hoặc scripts/secrets.env (không bao giờ in key)."""
    env_val = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_val:
        return env_val

    secrets_file = repo_root / "scripts" / "secrets.env"
    if secrets_file.is_file():
        for raw_line in secrets_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "GEMINI_API_KEY":
                cleaned = v.strip().strip('"').strip("'")
                if cleaned:
                    return cleaned
    return ""


def load_samples(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "findings" in data:
        return list(data["findings"])
    if isinstance(data, list):
        return data
    raise ValueError(f"Unsupported sample dataset format in {path}")


def sample_to_unified(sample: dict[str, Any]) -> UnifiedComplianceFinding:
    res = sample["resource"]
    return UnifiedComplianceFinding(
        finding_id=sample["finding_id"],
        source=sample["source"],
        category=ComplianceCategory(sample["category"]),
        severity=Severity(sample["severity"]),
        status=FindingStatus(sample.get("status", "fail")),
        finding_type=FindingType(sample.get("finding_type", "check")),
        resource=K8sResource(
            kind=res["kind"],
            name=res["name"],
            namespace=res.get("namespace"),
        ),
        workload_kind=sample.get("workload_kind"),
        workload_name=sample.get("workload_name"),
        title=sample["title"],
        description=sample.get("description", ""),
        raw_metadata=sample.get("raw_metadata"),
    )


def verify_layer1(
    sample: dict[str, Any],
    yaml_fix: str | None,
    explanation_text: str,
) -> dict[str, bool]:
    """
    Kiểm chứng tự động Tầng 1:
      - yaml_valid: parse được ≥ 1 document YAML bằng yaml.safe_load_all
      - no_placeholders: không còn YOUR_* / ${...} / <your-...>
      - scope_correct:
          * kube-bench worker-node (CIS-3.x): không được trả Deployment/Pod YAML
          * workload Kyverno/Trivy: YAML hoặc giải thích nhắc đúng workload_name hoặc image
    """
    if not yaml_fix or not yaml_fix.strip():
        return {
            "yaml_valid": False,
            "no_placeholders": False,
            "scope_correct": False,
            "auto_pass": False,
        }

    docs: list[Any] = []
    yaml_valid = False
    try:
        docs = [d for d in yaml.safe_load_all(yaml_fix) if d is not None]
        yaml_valid = len(docs) > 0 and all(isinstance(d, dict) for d in docs)
    except Exception:
        yaml_valid = False

    no_placeholders = not any(p.search(yaml_fix) for p in _PLACEHOLDER_PATTERNS)

    combined = f"{explanation_text}\n{yaml_fix}".lower()
    is_node_cis = sample["source"] == "kube-bench" and str(sample["finding_id"]).upper().startswith("CIS-3.")
    if is_node_cis:
        # Lỗi kubelet/node KHÔNG được sửa bằng Deployment hay Pod manifest
        bad_kinds = {"deployment", "pod", "statefulset", "daemonset"}
        emits_workload_kind = any(
            isinstance(d, dict) and str(d.get("kind", "")).lower() in bad_kinds
            for d in docs
        )
        scope_correct = yaml_valid and not emits_workload_kind
    else:
        wl_name = (sample.get("workload_name") or sample["resource"]["name"] or "").lower()
        img = str((sample.get("raw_metadata") or {}).get("image") or "").lower()
        img_repo = img.split(":", 1)[0] if img else ""
        scope_correct = bool(
            (wl_name and wl_name in combined)
            or (img_repo and img_repo in combined)
        )

    auto_pass = yaml_valid and no_placeholders and scope_correct
    return {
        "yaml_valid": yaml_valid,
        "no_placeholders": no_placeholders,
        "scope_correct": scope_correct,
        "auto_pass": auto_pass,
    }


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((p / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def build_mock_recommender(model: str = "gemini-3.5-flash-lite") -> AIRecommender:
    """Tạo AIRecommender giả lập trả structured JSON hợp lệ (0 network, dùng cho --mock và pytest)."""
    rec = AIRecommender(api_key="mock-key", model=model, max_retries=1)

    async def _fake_call_gemini(prompt: str):
        is_enriched = "Real Workload & Scanner Context" in prompt
        is_cis_node = "CIS-3." in prompt
        if is_cis_node:
            yaml_snippet = (
                "apiVersion: node.eks.aws/v1alpha1\n"
                "kind: NodeConfig\n"
                "spec:\n"
                "  kubelet:\n"
                "    config:\n"
                "      authentication:\n"
                "        anonymous:\n"
                "          enabled: false\n"
            )
            cis = ["3.2.1"]
        else:
            m_res = re.search(r"Resource:\s*(\w+)/([^\s]+)\s+in namespace '([^']+)'", prompt)
            wl_name = m_res.group(2) if m_res else "workload-a-poor"
            wl_name = re.sub(r"-[a-f0-9]{8,10}$", "", wl_name)
            ns = m_res.group(3) if m_res else "compliance-test"
            yaml_snippet = (
                f"apiVersion: apps/v1\nkind: Deployment\nmetadata:\n"
                f"  name: {wl_name}\n  namespace: {ns}\n"
                f"spec:\n  template:\n    spec:\n      containers:\n"
                f"        - name: app\n          securityContext:\n"
                f"            allowPrivilegeEscalation: false\n"
            )
            cis = ["5.2.6"]

        payload = {
            "root_cause": (
                "Context-enriched mock analysis of compliance violation on target resource."
                if is_enriched
                else "Basic mock analysis of compliance violation."
            ),
            "yaml_fix": yaml_snippet,
            "impact_if_unfixed": "Increases attack surface if left unmitigated.",
            "cis_references": cis,
            "urgency": "soon",
            "confidence": 0.9 if is_enriched else 0.78,
        }
        resp = MagicMock()
        resp.text = json.dumps(payload)
        usage = MagicMock()
        usage.prompt_token_count = 1250 if is_enriched else 480
        usage.candidates_token_count = 320 if is_enriched else 260
        usage.thoughts_token_count = 200
        usage.total_token_count = usage.prompt_token_count + usage.candidates_token_count + usage.thoughts_token_count
        resp.usage_metadata = usage
        return resp

    rec._call_gemini = _fake_call_gemini  # type: ignore[method-assign]
    return rec


async def run_experiment(
    samples: list[dict[str, Any]],
    *,
    ai_recommender: AIRecommender,
    strategies: list[str],
    runs: int,
    delay_seconds: float,
    out_dir: Path,
    seed: int = 42,
    retry_failed: bool = False,
) -> dict[str, Any]:
    """Chạy toàn bộ ma trận thực nghiệm (hoặc chỉ chạy lại các lượt lỗi với `retry_failed=True`)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rule_recommender = RuleBasedRecommender()

    # Nạp lại các lượt AI đã thành công từ raw_outputs.json nếu --retry-failed
    cached_ok: dict[tuple[str, str, int], dict[str, Any]] = {}
    raw_path = out_dir / "raw_outputs.json"
    if retry_failed and raw_path.is_file():
        for prev in json.loads(raw_path.read_text(encoding="utf-8")):
            if prev.get("approach") != "rule_based" and prev.get("available"):
                cached_ok[(prev["sample_id"], prev["approach"], int(prev["run"]))] = prev

    rows: list[dict[str, Any]] = []
    raw_outputs: list[dict[str, Any]] = []
    # Lưu lượt 1 cho blind_sheet: sample_id -> approach -> normalized display dict
    run1_candidates: dict[str, dict[str, dict[str, Any]]] = {}

    for sample in samples:
        sid = sample["sample_id"]
        unified = sample_to_unified(sample)
        run1_candidates[sid] = {}

        # 1. Rule-based (chạy 1 lượt, deterministic, $0)
        t0 = time.perf_counter()
        rule_rec = rule_recommender.get_recommendation(unified)
        rule_lat = round((time.perf_counter() - t0) * 1000.0, 3)

        if rule_rec is not None:
            l1 = verify_layer1(sample, rule_rec.yaml_fix, f"{rule_rec.title}\n{rule_rec.fix_description}")
            row = {
                "sample_id": sid,
                "group": sample["group"],
                "finding_id": unified.finding_id,
                "source": unified.source,
                "severity": unified.severity.value,
                "approach": "rule_based",
                "run": 1,
                "model": "",
                "rule_id": rule_rec.rule_id,
                "available": True,
                "json_valid": True,
                **l1,
                "latency_ms": rule_lat,
                "input_tokens": 0,
                "output_tokens": 0,
                "estimated_cost_usd": 0.0,
                "urgency": "",
                "confidence": "",
                "error": "",
            }
            raw_outputs.append({**row, "explanation": rule_rec.fix_description, "yaml_fix": rule_rec.yaml_fix, "references": rule_rec.reference})
            run1_candidates[sid]["rule_based"] = {
                "available": True,
                "summary": rule_rec.title,
                "explanation": rule_rec.fix_description,
                "yaml_fix": rule_rec.yaml_fix,
                "references": rule_rec.reference,
                "layer1": l1,
            }
        else:
            row = {
                "sample_id": sid,
                "group": sample["group"],
                "finding_id": unified.finding_id,
                "source": unified.source,
                "severity": unified.severity.value,
                "approach": "rule_based",
                "run": 1,
                "model": "",
                "rule_id": "",
                "available": False,
                "json_valid": False,
                "yaml_valid": False,
                "no_placeholders": False,
                "scope_correct": False,
                "auto_pass": False,
                "latency_ms": rule_lat,
                "input_tokens": 0,
                "output_tokens": 0,
                "estimated_cost_usd": 0.0,
                "urgency": "",
                "confidence": "",
                "error": "no_matching_rule",
            }
            raw_outputs.append({**row, "explanation": "", "yaml_fix": "", "references": ""})
            run1_candidates[sid]["rule_based"] = {
                "available": False,
                "summary": "(No recommendation produced)",
                "explanation": "No recommendation available for this finding.",
                "yaml_fix": "",
                "references": "",
                "layer1": {"yaml_valid": False, "no_placeholders": False, "scope_correct": False, "auto_pass": False},
            }
        rows.append(row)

        # 2. AI strategies × runs
        for strategy in strategies:
            approach = f"ai_{strategy}"
            for run_idx in range(1, runs + 1):
                prev_ok = cached_ok.get((sid, approach, run_idx))
                if prev_ok is not None:
                    row = {k: prev_ok[k] for k in _RESULT_CSV_FIELDS}
                    rows.append(row)
                    raw_outputs.append(prev_ok)
                    if run_idx == 1:
                        run1_candidates[sid][approach] = {
                            "available": True,
                            "summary": prev_ok.get("root_cause", ""),
                            "explanation": f"Impact if unfixed: {prev_ok.get('impact_if_unfixed', '')}",
                            "yaml_fix": prev_ok.get("yaml_fix", ""),
                            "references": prev_ok.get("references", "None"),
                            "layer1": {
                                "yaml_valid": bool(prev_ok["yaml_valid"]),
                                "no_placeholders": bool(prev_ok["no_placeholders"]),
                                "scope_correct": bool(prev_ok["scope_correct"]),
                                "auto_pass": bool(prev_ok["auto_pass"]),
                            },
                        }
                    continue

                t_ai = time.perf_counter()
                try:
                    ai_rec = await ai_recommender.recommend(unified, strategy=strategy)  # type: ignore[arg-type]
                    l1 = verify_layer1(sample, ai_rec.yaml_fix, f"{ai_rec.root_cause}\n{ai_rec.impact_if_unfixed}")
                    row = {
                        "sample_id": sid,
                        "group": sample["group"],
                        "finding_id": unified.finding_id,
                        "source": unified.source,
                        "severity": unified.severity.value,
                        "approach": approach,
                        "run": run_idx,
                        "model": ai_rec.model,
                        "rule_id": "",
                        "available": True,
                        "json_valid": True,
                        **l1,
                        "latency_ms": ai_rec.latency_ms or 0.0,
                        "input_tokens": ai_rec.input_tokens,
                        "output_tokens": ai_rec.output_tokens,
                        "estimated_cost_usd": ai_rec.estimated_cost_usd,
                        "urgency": ai_rec.urgency,
                        "confidence": ai_rec.confidence,
                        "error": "",
                    }
                    refs = ", ".join(ai_rec.cis_references) if ai_rec.cis_references else "None"
                    raw_outputs.append({
                        **row,
                        "root_cause": ai_rec.root_cause,
                        "impact_if_unfixed": ai_rec.impact_if_unfixed,
                        "yaml_fix": ai_rec.yaml_fix,
                        "references": refs,
                    })
                    if run_idx == 1:
                        run1_candidates[sid][approach] = {
                            "available": True,
                            "summary": ai_rec.root_cause,
                            "explanation": f"Impact if unfixed: {ai_rec.impact_if_unfixed}",
                            "yaml_fix": ai_rec.yaml_fix,
                            "references": refs,
                            "layer1": l1,
                        }
                except Exception as exc:
                    err_lat = round((time.perf_counter() - t_ai) * 1000.0, 2)
                    row = {
                        "sample_id": sid,
                        "group": sample["group"],
                        "finding_id": unified.finding_id,
                        "source": unified.source,
                        "severity": unified.severity.value,
                        "approach": approach,
                        "run": run_idx,
                        "model": ai_recommender.model,
                        "rule_id": "",
                        "available": False,
                        "json_valid": False,
                        "yaml_valid": False,
                        "no_placeholders": False,
                        "scope_correct": False,
                        "auto_pass": False,
                        "latency_ms": err_lat,
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "estimated_cost_usd": 0.0,
                        "urgency": "",
                        "confidence": "",
                        "error": str(exc)[:500],
                    }
                    raw_outputs.append({**row, "yaml_fix": "", "references": ""})
                    if run_idx == 1:
                        run1_candidates[sid][approach] = {
                            "available": False,
                            "summary": "(Generation error)",
                            "explanation": f"Error: {str(exc)[:200]}",
                            "yaml_fix": "",
                            "references": "",
                            "layer1": {"yaml_valid": False, "no_placeholders": False, "scope_correct": False, "auto_pass": False},
                        }
                rows.append(row)

                if delay_seconds > 0:
                    await asyncio.sleep(delay_seconds)

    # Write results.csv
    with (out_dir / "results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(_RESULT_CSV_FIELDS))
        writer.writeheader()
        writer.writerows(rows)

    # Write raw_outputs.json
    (out_dir / "raw_outputs.json").write_text(
        json.dumps(raw_outputs, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Build summary
    summary = _compute_summary(rows, model=ai_recommender.model, num_samples=len(samples), runs=runs)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (out_dir / "summary.md").write_text(_render_summary_md(summary), encoding="utf-8")

    # Build blinded evaluation packet (Run 1)
    _write_blind_packet(samples, run1_candidates, out_dir=out_dir, seed=seed)

    return summary


def _compute_summary(rows: list[dict[str, Any]], *, model: str, num_samples: int, runs: int) -> dict[str, Any]:
    by_approach: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_approach.setdefault(r["approach"], []).append(r)

    approaches_summary: dict[str, dict[str, Any]] = {}
    for approach, items in sorted(by_approach.items()):
        total = len(items)
        avail = [x for x in items if x["available"]]
        n_avail = len(avail)
        latencies = [float(x["latency_ms"]) for x in avail]
        in_toks = [int(x["input_tokens"]) for x in avail]
        out_toks = [int(x["output_tokens"]) for x in avail]
        total_cost = sum(float(x["estimated_cost_usd"]) for x in avail)

        # Cross-run consistency (cho AI khi runs > 1)
        by_sample: dict[str, list[dict[str, Any]]] = {}
        for x in items:
            by_sample.setdefault(x["sample_id"], []).append(x)
        consistent_samples = 0
        for s_items in by_sample.values():
            all_yaml_ok = all(bool(x["yaml_valid"]) for x in s_items)
            urgencies = {x["urgency"] for x in s_items if x["available"]}
            if all_yaml_ok and len(urgencies) <= 1:
                consistent_samples += 1

        approaches_summary[approach] = {
            "total_calls": total,
            "available_count": n_avail,
            "error_count": total - n_avail,
            "coverage_pct": round((n_avail / total) * 100.0, 2) if total else 0.0,
            "json_valid_pct": round((sum(1 for x in items if x["json_valid"]) / total) * 100.0, 2) if total else 0.0,
            "yaml_valid_pct": round((sum(1 for x in items if x["yaml_valid"]) / total) * 100.0, 2) if total else 0.0,
            "no_placeholders_pct": round((sum(1 for x in items if x["no_placeholders"]) / total) * 100.0, 2) if total else 0.0,
            "scope_correct_pct": round((sum(1 for x in items if x["scope_correct"]) / total) * 100.0, 2) if total else 0.0,
            "auto_pass_pct": round((sum(1 for x in items if x["auto_pass"]) / total) * 100.0, 2) if total else 0.0,
            "repeat_consistency_pct": round((consistent_samples / len(by_sample)) * 100.0, 2) if by_sample else 0.0,
            "latency_avg_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            "latency_p50_ms": _percentile(latencies, 50),
            "latency_p95_ms": _percentile(latencies, 95),
            "avg_input_tokens": round(sum(in_toks) / len(in_toks), 1) if in_toks else 0.0,
            "avg_output_tokens": round(sum(out_toks) / len(out_toks), 1) if out_toks else 0.0,
            "total_input_tokens": sum(in_toks),
            "total_output_tokens": sum(out_toks),
            "total_cost_usd": round(total_cost, 6),
            "cost_per_1000_calls_usd": round((total_cost / n_avail) * 1000.0, 4) if n_avail else 0.0,
        }

    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "model": model,
        "num_samples": num_samples,
        "runs_per_strategy": runs,
        "approaches": approaches_summary,
    }


def _render_summary_md(summary: dict[str, Any]) -> str:
    lines = [
        "# Kết quả Tầng 1 (Kiểm chứng tự động & Hiệu năng/Chi phí)",
        "",
        f"- **Thời điểm (UTC):** {summary['generated_at_utc']}",
        f"- **Model AI:** `{summary['model']}`",
        f"- **Quy mô:** {summary['num_samples']} mẫu × {summary['runs_per_strategy']} lần lặp/chiến lược AI",
        "",
        "| Phương án | Calls | Coverage | JSON OK | YAML OK | No Placeholder | Scope OK | Auto Pass | Repeat Consist. | Latency avg/p50/p95 (ms) | Avg Tok (in/out) | Total Cost | Cost / 1,000 calls |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for approach, s in summary["approaches"].items():
        lat = f"{s['latency_avg_ms']} / {s['latency_p50_ms']} / {s['latency_p95_ms']}"
        tok = f"{s['avg_input_tokens']} / {s['avg_output_tokens']}"
        lines.append(
            f"| `{approach}` | {s['total_calls']} | {s['coverage_pct']}% | {s['json_valid_pct']}% | "
            f"{s['yaml_valid_pct']}% | {s['no_placeholders_pct']}% | {s['scope_correct_pct']}% | "
            f"{s['auto_pass_pct']}% | {s['repeat_consistency_pct']}% | {lat} | {tok} | "
            f"${s['total_cost_usd']:.5f} | ${s['cost_per_1000_calls_usd']:.2f} |"
        )
    lines.append("")
    return "\n".join(lines)


def _write_blind_packet(
    samples: list[dict[str, Any]],
    run1_candidates: dict[str, dict[str, dict[str, Any]]],
    *,
    out_dir: Path,
    seed: int,
) -> None:
    """
    Xuất bảng chấm mù lượt 1: xáo ngẫu nhiên `Option A / B / C` cho từng finding,
    chuẩn hóa cùng bố cục và ẩn hoàn toàn tên nguồn / tên model / rule_id.
    """
    rng = random.Random(seed)
    labels = ["Option A", "Option B", "Option C"]
    key_map: dict[str, dict[str, str]] = {}
    sheet_lines: list[str] = [
        "# Bảng chấm tay mù (Blinded Evaluation Sheet — Lượt 1)",
        "",
        "Chấm mỗi Option theo thang **1–5** cho 3 tiêu chí (`accuracy`, `applicability`, `specificity`) ",
        "theo neo trong `docs/experiments/ai-rubric.md` và điền vào `blind_scores_template.csv`.",
        "Thứ tự Option A/B/C đã được xáo trộn ngẫu nhiên độc lập cho từng mẫu.",
        "",
    ]
    csv_rows: list[dict[str, Any]] = []

    for sample in samples:
        sid = sample["sample_id"]
        cands = run1_candidates[sid]
        approaches = sorted(cands.keys())
        rng.shuffle(approaches)

        key_map[sid] = {}
        res = sample["resource"]
        sheet_lines.extend([
            "---",
            "",
            f"## {sid} — `{sample['finding_id']}` ({sample['source']}, {sample['severity'].upper()})",
            f"- **Target:** `{res['kind']}/{res['name']}` (namespace: `{res.get('namespace') or 'cluster-wide'}`)",
            f"- **Title:** {sample['title']}",
            f"- **Description:** {sample['description'][:400]}",
            "",
        ])

        for label, approach in zip(labels, approaches):
            key_map[sid][label] = approach
            item = cands[approach]
            l1 = item["layer1"]
            l1_badge = (
                f"YAML={'OK' if l1['yaml_valid'] else 'FAIL'}, "
                f"NoPlaceholder={'OK' if l1['no_placeholders'] else 'FAIL'}, "
                f"Scope={'OK' if l1['scope_correct'] else 'FAIL'}"
            )
            sheet_lines.extend([
                f"### {label}",
                f"- **Layer-1 automated check:** {l1_badge}",
                f"- **Analysis / Action:** {item['summary']}",
                f"- **Details:** {item['explanation']}",
                f"- **References:** {item['references'] or 'None'}",
                "",
                "```yaml",
                (item["yaml_fix"] or "# (No YAML provided)").rstrip(),
                "```",
                "",
            ])
            csv_rows.append({
                "sample_id": sid,
                "finding_id": sample["finding_id"],
                "option": label,
                "l1_yaml_valid": l1["yaml_valid"],
                "l1_no_placeholders": l1["no_placeholders"],
                "l1_scope_correct": l1["scope_correct"],
                "accuracy": "",
                "applicability": "",
                "specificity": "",
                "notes": "",
            })

    (out_dir / "blind_sheet.md").write_text("\n".join(sheet_lines), encoding="utf-8")
    (out_dir / "blind_key.json").write_text(
        json.dumps({"seed": seed, "mapping": key_map}, indent=2) + "\n",
        encoding="utf-8",
    )
    with (out_dir / "blind_scores_template.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "sample_id",
                "finding_id",
                "option",
                "l1_yaml_valid",
                "l1_no_placeholders",
                "l1_scope_correct",
                "accuracy",
                "applicability",
                "specificity",
                "notes",
            ],
        )
        writer.writeheader()
        writer.writerows(csv_rows)


def decode_blind_scores(scores_csv: Path, key_json: Path, out_dir: Path) -> dict[str, Any]:
    """Giải mã CSV chấm tay mù bằng blind_key.json và tổng hợp bảng so sánh cuối cùng."""
    mapping = json.loads(key_json.read_text(encoding="utf-8"))["mapping"]
    grouped: dict[str, list[dict[str, float]]] = {}

    with scores_csv.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sid = row["sample_id"].strip()
            opt = row["option"].strip()
            approach = mapping[sid][opt]
            if not (row.get("accuracy") and row.get("applicability") and row.get("specificity")):
                raise ValueError(f"Missing score in {scores_csv} for {sid} / {opt}")
            grouped.setdefault(approach, []).append({
                "accuracy": float(row["accuracy"]),
                "applicability": float(row["applicability"]),
                "specificity": float(row["specificity"]),
            })

    report: dict[str, dict[str, float | int]] = {}
    for approach, scores in sorted(grouped.items()):
        n = len(scores)
        avg_acc = round(sum(s["accuracy"] for s in scores) / n, 2)
        avg_app = round(sum(s["applicability"] for s in scores) / n, 2)
        avg_spec = round(sum(s["specificity"] for s in scores) / n, 2)
        applicable_pct = round((sum(1 for s in scores if s["applicability"] >= 4.0) / n) * 100.0, 1)
        overall = round((avg_acc + avg_app + avg_spec) / 3.0, 2)
        report[approach] = {
            "count": n,
            "accuracy_avg": avg_acc,
            "applicability_avg": avg_app,
            "applicability_ge4_pct": applicable_pct,
            "specificity_avg": avg_spec,
            "overall_avg": overall,
        }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "rubric_decoded.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    md = [
        "# Tổng hợp điểm Rubric Tầng 2 (Sau khi giải mã bảng mù)",
        "",
        "| Phương án | Số mẫu | Accuracy (1–5) | Applicability (1–5) | Tỷ lệ áp dụng được (≥ 4) | Specificity (1–5) | Trung bình chung |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for approach, s in report.items():
        md.append(
            f"| `{approach}` | {s['count']} | {s['accuracy_avg']} | {s['applicability_avg']} | "
            f"{s['applicability_ge4_pct']}% | {s['specificity_avg']} | **{s['overall_avg']}** |"
        )
    md.append("")
    (out_dir / "rubric_decoded.md").write_text("\n".join(md), encoding="utf-8")
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Offline AI Recommender Rubric Experiment Runner")
    p.add_argument(
        "--samples",
        type=Path,
        default=_REPO_ROOT / "docs" / "experiments" / "sample-findings-20.json",
        help="Path to sample findings JSON",
    )
    p.add_argument("--out-dir", type=Path, required=True, help="Directory to write results & blind sheets")
    p.add_argument("--runs", type=int, default=3, help="Number of AI repeats per strategy (default: 3)")
    p.add_argument(
        "--strategies",
        type=str,
        default="basic,context_enriched",
        help="Comma-separated AI strategies (default: basic,context_enriched)",
    )
    p.add_argument("--model", type=str, default="gemini-3.5-flash-lite", help="Gemini model ID")
    p.add_argument(
        "--delay",
        type=float,
        default=4.2,
        help="Delay (seconds) between live AI calls (default 4.2s fits Gemini Free Tier 15 RPM)",
    )
    p.add_argument("--seed", type=int, default=42, help="Random seed for blind option shuffling")
    p.add_argument("--mock", action="store_true", help="Run with mocked Gemini (0 network, 0 cost)")
    p.add_argument(
        "--retry-failed",
        action="store_true",
        help="Keep succeeded rows in out-dir/raw_outputs.json and re-run only failed AI rows",
    )
    p.add_argument("--decode-scores", type=Path, default=None, help="Decode a completed blind scores CSV")
    p.add_argument("--key", type=Path, default=None, help="Path to blind_key.json (required with --decode-scores)")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.decode_scores is not None:
        if args.key is None:
            print("ERROR: --key is required with --decode-scores", file=sys.stderr)
            return 2
        report = decode_blind_scores(args.decode_scores, args.key, args.out_dir)
        print(json.dumps(report, indent=2))
        return 0

    samples = load_samples(args.samples)
    strategies = [s.strip() for s in args.strategies.split(",") if s.strip()]

    if args.mock:
        ai_rec = build_mock_recommender(model=args.model)
        delay = 0.0
    else:
        api_key = load_api_key()
        if not api_key:
            print("ERROR: GEMINI_API_KEY not found in env or scripts/secrets.env", file=sys.stderr)
            return 1
        ai_rec = AIRecommender(api_key=api_key, model=args.model)
        delay = args.delay

    summary = asyncio.run(
        run_experiment(
            samples,
            ai_recommender=ai_rec,
            strategies=strategies,
            runs=args.runs,
            delay_seconds=delay,
            out_dir=args.out_dir,
            seed=args.seed,
            retry_failed=args.retry_failed,
        )
    )
    print(f"Completed rubric run -> {args.out_dir}")
    print(_render_summary_md(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
