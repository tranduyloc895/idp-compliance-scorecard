# Kết quả Tầng 1 (Kiểm chứng tự động & Hiệu năng/Chi phí)

- **Thời điểm (UTC):** 2026-12-22T09:42:37.691383+00:00
- **Model AI:** `gemini-3.5-flash-lite`
- **Quy mô:** 20 mẫu × 3 lần lặp/chiến lược AI

| Phương án | Calls | Coverage | JSON OK | YAML OK | No Placeholder | Scope OK | Auto Pass | Repeat Consist. | Latency avg/p50/p95 (ms) | Avg Tok (in/out) | Total Cost | Cost / 1,000 calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ai_basic` | 60 | 100.0% | 100.0% | 100.0% | 100.0% | 86.67% | 86.67% | 85.0% | 3064.72 / 1630.46 / 8469.17 | 712.0 / 219.4 | $0.04572 | $0.76 |
| `ai_context_enriched` | 60 | 100.0% | 100.0% | 98.33% | 100.0% | 100.0% | 98.33% | 85.0% | 4038.17 / 2063.28 / 9753.52 | 2660.7 / 264.6 | $0.08758 | $1.46 |
| `rule_based` | 20 | 90.0% | 90.0% | 90.0% | 90.0% | 90.0% | 90.0% | 90.0% | 0.49 / 0.48 / 1.0 | 0.0 / 0.0 | $0.00000 | $0.00 |
