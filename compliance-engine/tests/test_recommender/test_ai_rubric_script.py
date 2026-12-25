"""
Tests cho script thực nghiệm rubric offline (`scripts/run_ai_rubric.py`)
và bộ mẫu 20 finding (`docs/experiments/sample-findings-20.json`).

Chạy hoàn toàn offline bằng Gemini giả lập (`--mock`), 0 network, $0.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).parents[3]
SAMPLES_PATH = REPO_ROOT / "docs" / "experiments" / "sample-findings-20.json"
RUBRIC_DOC = REPO_ROOT / "docs" / "experiments" / "ai-rubric.md"
SCRIPT_PATH = REPO_ROOT / "compliance-engine" / "scripts" / "run_ai_rubric.py"
SAVED_RAW_PATH = REPO_ROOT / "docs" / "evidence" / "ai" / "20261222-rubric" / "raw_outputs.json"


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
    # S03 không có digest nên SC-001 chỉ hướng dẫn, không kèm bản vá (17/20)
    assert summary["approaches"]["rule_based"]["auto_pass_pct"] == 85.0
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


def test_normalize_yaml_strips_rule_markers_and_preserves_parsed_yaml():
    mod = _load_script_module()
    raw_yaml = (
        "# Fix Template: require-run-as-non-root (WS-001)\n"
        "# Reference: CIS Kubernetes Benchmark v1.8 5.2.7\n"
        "# Target: Deployment/workload-a-poor (namespace: compliance-test, container: app)\n"
        "# Note: Some root-based images require unprivileged variant (WS-001 / CIS-EKS-3.2.1).\n"
        "\n"
        "apiVersion: apps/v1\n"
        "kind: Deployment\n"
        "metadata:\n"
        "  name: workload-a-poor\n"
        "spec:\n"
        "  template:\n"
        "    spec:\n"
        "      securityContext:\n"
        "        runAsNonRoot: true\n"
    )
    cleaned = mod.normalize_yaml_for_blind(raw_yaml)
    assert "Fix Template" not in cleaned
    assert "# Reference" not in cleaned
    assert "# Target" not in cleaned
    assert not re.search(r"\b(?:WS|SC|PC|CS)-\d+\b", cleaned, re.IGNORECASE)
    assert not re.search(r"\bCIS-EKS", cleaned, re.IGNORECASE)
    assert "# Note: Some root-based images require unprivileged variant" in cleaned
    assert list(yaml.safe_load_all(cleaned)) == list(yaml.safe_load_all(raw_yaml))


def test_rebuild_blind_from_saved_raw_outputs_without_gemini(tmp_path):
    assert SAVED_RAW_PATH.is_file()
    mod = _load_script_module()

    raw_rows = json.loads(SAVED_RAW_PATH.read_text(encoding="utf-8"))
    for row in raw_rows:
        y = row.get("yaml_fix") or ""
        if not y.strip():
            continue
        cleaned = mod.normalize_yaml_for_blind(y)
        assert "Fix Template" not in cleaned
        assert not re.search(r"^\s*#\s*(?:Reference|Target)\b", cleaned, re.IGNORECASE | re.MULTILINE)
        assert not re.search(r"\b(?:WS|SC|PC|CS)-\d+\b", cleaned, re.IGNORECASE)
        assert not re.search(r"\bCIS-EKS", cleaned, re.IGNORECASE)
        if row.get("yaml_valid"):
            assert list(yaml.safe_load_all(cleaned)) == list(yaml.safe_load_all(y))

    out1 = tmp_path / "judge1"
    out2 = tmp_path / "judge2"
    key1 = tmp_path / "keys" / "key1.json"
    key2 = tmp_path / "keys" / "key2.json"

    assert mod.main([
        "--rebuild-blind", str(SAVED_RAW_PATH),
        "--samples", str(SAMPLES_PATH),
        "--seed", "20261225",
        "--out-dir", str(out1),
        "--key-out", str(key1),
    ]) == 0
    assert mod.main([
        "--rebuild-blind", str(SAVED_RAW_PATH),
        "--samples", str(SAMPLES_PATH),
        "--seed", "20260808",
        "--out-dir", str(out2),
        "--key-out", str(key2),
    ]) == 0

    # Key được ghi ra ngoài out_dir khi truyền --key-out
    assert key1.is_file() and not (out1 / "blind_key.json").exists()
    assert key2.is_file() and not (out2 / "blind_key.json").exists()

    for out_dir in (out1, out2):
        sheet = (out_dir / "blind_sheet.md").read_text(encoding="utf-8")
        assert "Fix Template" not in sheet
        assert not re.search(r"\b(?:WS|SC|PC|CS)-\d+\b", sheet, re.IGNORECASE)
        assert not re.search(r"\bCIS-EKS", sheet, re.IGNORECASE)
        for leaked in ("rule_based", "ai_basic", "ai_context_enriched", "gemini-3.5-flash-lite"):
            assert leaked not in sheet
        with (out_dir / "blind_scores_template.csv").open(encoding="utf-8") as f:
            assert len(list(csv.DictReader(f))) == 60

    map1 = json.loads(key1.read_text(encoding="utf-8"))["mapping"]
    map2 = json.loads(key2.read_text(encoding="utf-8"))["mapping"]
    assert map1 != map2

