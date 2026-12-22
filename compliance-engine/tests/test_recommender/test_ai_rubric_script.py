"""
Tests cho script thực nghiệm rubric offline (`scripts/run_ai_rubric.py`)
và bộ mẫu 20 finding (`docs/experiments/sample-findings-20.json`).

Chạy hoàn toàn offline bằng Gemini giả lập (`--mock`), 0 network, $0.
"""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

REPO_ROOT = Path(__file__).parents[3]
SAMPLES_PATH = REPO_ROOT / "docs" / "experiments" / "sample-findings-20.json"
RUBRIC_DOC = REPO_ROOT / "docs" / "experiments" / "ai-rubric.md"
SCRIPT_PATH = REPO_ROOT / "compliance-engine" / "scripts" / "run_ai_rubric.py"


def _load_script_module():
    spec = importlib.util.spec_from_file_location("run_ai_rubric", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_sample_dataset_and_rubric_doc_exist_with_20_findings():
    assert RUBRIC_DOC.is_file()
    assert SAMPLES_PATH.is_file()
    data = json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))
    assert data["count"] == 20
    assert len(data["findings"]) == 20
    # 18 mẫu có rule + 2 mẫu unseen (expected_rule_id is None)
    assert sum(1 for x in data["findings"] if x["expected_rule_id"] is not None) == 18
    assert sum(1 for x in data["findings"] if x["expected_rule_id"] is None) == 2


def test_run_ai_rubric_mock_end_to_end_and_decode(tmp_path):
    mod = _load_script_module()
    out_dir = tmp_path / "rubric-out"

    rc = mod.main([
        "--samples", str(SAMPLES_PATH),
        "--out-dir", str(out_dir),
        "--runs", "3",
        "--model", "gemini-3.5-flash-lite",
        "--mock",
    ])
    assert rc == 0

    # Kiểm đủ 6 file đầu ra
    for fname in (
        "results.csv",
        "raw_outputs.json",
        "summary.json",
        "summary.md",
        "blind_sheet.md",
        "blind_scores_template.csv",
        "blind_key.json",
    ):
        assert (out_dir / fname).is_file(), fname

    # 20 rule + 20 * 2 strategies * 3 runs = 140 rows
    with (out_dir / "results.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 140

    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["num_samples"] == 20
    assert summary["runs_per_strategy"] == 3
    assert summary["approaches"]["rule_based"]["coverage_pct"] == 90.0  # 18/20
    assert summary["approaches"]["rule_based"]["auto_pass_pct"] == 90.0
    assert summary["approaches"]["ai_basic"]["coverage_pct"] == 100.0
    assert summary["approaches"]["ai_context_enriched"]["coverage_pct"] == 100.0
    assert summary["approaches"]["ai_context_enriched"]["cost_per_1000_calls_usd"] > 0

    # Blind sheet KHÔNG được lộ tên nguồn hay tên model
    blind_text = (out_dir / "blind_sheet.md").read_text(encoding="utf-8")
    for leaked in ("rule_based", "ai_basic", "ai_context_enriched", "gemini-3.5-flash-lite"):
        assert leaked not in blind_text

    # Điền điểm giả vào blind_scores_template.csv (60 dòng = 20 × 3) và giải mã
    key_data = json.loads((out_dir / "blind_key.json").read_text(encoding="utf-8"))["mapping"]
    filled_csv = out_dir / "blind_scores_filled.csv"
    with (out_dir / "blind_scores_template.csv").open(encoding="utf-8") as fin:
        tpl_rows = list(csv.DictReader(fin))
    assert len(tpl_rows) == 60

    score_by_approach = {
        "rule_based": ("4", "4", "4"),
        "ai_basic": ("3", "3", "3"),
        "ai_context_enriched": ("5", "5", "5"),
    }
    for r in tpl_rows:
        approach = key_data[r["sample_id"]][r["option"]]
        r["accuracy"], r["applicability"], r["specificity"] = score_by_approach[approach]

    with filled_csv.open("w", newline="", encoding="utf-8") as fout:
        writer = csv.DictWriter(fout, fieldnames=list(tpl_rows[0].keys()))
        writer.writeheader()
        writer.writerows(tpl_rows)

    rc_dec = mod.main([
        "--decode-scores", str(filled_csv),
        "--key", str(out_dir / "blind_key.json"),
        "--out-dir", str(out_dir),
    ])
    assert rc_dec == 0
    decoded = json.loads((out_dir / "rubric_decoded.json").read_text(encoding="utf-8"))
    assert decoded["ai_context_enriched"]["overall_avg"] == 5.0
    assert decoded["ai_context_enriched"]["applicability_ge4_pct"] == 100.0
    assert decoded["rule_based"]["overall_avg"] == 4.0
    assert decoded["ai_basic"]["overall_avg"] == 3.0
    assert decoded["ai_basic"]["applicability_ge4_pct"] == 0.0
    assert (out_dir / "rubric_decoded.md").is_file()
