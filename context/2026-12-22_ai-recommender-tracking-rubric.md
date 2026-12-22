# Chặng 2 buổi 6 phần 2 — Telemetry/CSV cho AI Recommender, cache theo `scan_id`, health không gọi generation và bộ rubric offline

**Ngày:** 2026-12-22
**Thành phần:** compliance-engine, backstage, docs
**Loại:** feature, fix, test

## Mô tả
Thực hiện Chặng 2 (PR `feat/ai-recommender`) hoàn thiện phần còn lại của **audit mục 5.4** trước khi chạy thực nghiệm Gemini thật ở Chặng 3:

1. **Ghi `RecommendationRecord` cho cả rule và AI + xuất CSV:**
   - Mở rộng `RecommendationRecord` (`rule_id`, `input_tokens`, `output_tokens`, `estimated_cost_usd`, `error`), `AIRecommendation` và `AISummary`/`RemediationPlan`/`AISummaryRecord` để ghi nhận đủ latency, model, token vào/ra (cộng cả `thoughts_token_count` vào `output_tokens` đúng cách tính phí Gemini), ước tính chi phí USD, `scan_id` và lỗi nếu có.
   - Ghi DB trong tất cả route khuyến nghị (`GET /findings/{id}/recommendation` cả hit và miss, `GET /findings/{id}/ai-recommendation` cả success và error, `GET /findings/{id}/compare-recommendations`, `POST /ai/batch-analyze`).
   - Thêm endpoint `GET /api/v1/recommendations/records` (kèm thống kê mean/p95 latency, tổng token, chi phí và **\$/1,000 lượt**) và `GET /api/v1/recommendations/export.csv`.
   - Cập nhật model mặc định sang `gemini-3.5-flash-lite` (đã xác minh trực tiếp qua `models.list()` của API key; `gemini-2.5-flash` đã deprecated từ 2026-12-01 và tự động định tuyến sang `gemini-3.5-flash-lite`).
   - Bổ sung khối **Real Workload & Scanner Context** từ `finding.raw_metadata` (`container_name`, `image`, `package`, `fixed_version`, `vulnerability_ids`, `test_number`...) và ràng buộc phạm vi EKS/kubelet/Trivy vào `context_enriched` prompt, giữ `basic` prompt tối giản để so sánh đối chứng rõ ràng.
2. **Cache theo `scan_id` & Health check không gọi generation:**
   - Đổi Redis cache key của AI summary thành `ai:summary:scan:{scan_id}`, remediation plan thành `ai:remediation-plan:scan:{scan_id}`, và AI recommendation thành `ai_rec:{scan_id}:{finding_id}:{strategy}` — bỏ hẳn key `:latest` và ngăn trả kết quả cũ khi scan mới có dữ liệu finding khác.
   - Lọc `POST /api/v1/ai/batch-analyze` theo `scan_id` (mặc định là scan hoàn thành gần nhất) để tránh lặp bản ghi giữa nhiều scan.
   - Thay `AIRecommender.health_check()` từ `generate_content` sang `client.models.get(model=self.model)` (metadata-only, **0 token, \$0**) kèm TTL cache 60s trong bộ nhớ để kubelet readiness/liveness probe mỗi 10–15s không tạo nhiễu hay tốn phí.
3. **Rubric, bộ 20 mẫu từ evidence thật và script chạy offline:**
   - Tạo `docs/experiments/ai-rubric.md` mô tả quy trình đánh giá 2 tầng (Tầng 1 kiểm chứng tự động + Tầng 2 chấm tay mù có neo 1–5 cho `Accuracy`, `Applicability`, `Specificity`, mục tiêu ≥ 80% áp dụng được và chuẩn hóa \$/1,000 lượt, nêu rõ Threats to Validity).
   - Tạo `docs/experiments/sample-findings-20.json`: 18 finding FAIL thật từ `docs/evidence/aws/20261210T062126Z-smoke/` (7 Kyverno A, 2 Kyverno C, 3 Trivy P2 image checks C, 3 Trivy CVE đại diện gồm 1 CVE `cvss_fallback` của A, 3 kube-bench EKS FAIL `CIS-3.2.1/3.2.2/3.2.6`) + 2 finding ngoài tập luật (`KYV-disallow-host-namespaces`, `CIS-5.4.1`).
   - Tạo `compliance-engine/scripts/run_ai_rubric.py`: chạy thực nghiệm offline (hỗ trợ `--mock` và Gemini thật đọc key từ env/`scripts/secrets.env`, không in key), xuất `results.csv`, `raw_outputs.json`, `summary.json`, `summary.md`, `blind_sheet.md`, `blind_scores_template.csv`, `blind_key.json`, và hỗ trợ `--decode-scores` để giải mã điểm chấm tay mù.

## Các file đã thay đổi
- `compliance-engine/app/config.py`, `.env.example`, `docker-compose.yml` — đổi `GEMINI_MODEL` mặc định sang `gemini-3.5-flash-lite`.
- `compliance-engine/app/models/recommendation.py`, `app/models/ai_summary.py` — thêm các cột/trường `rule_id`, `model`, `input_tokens`, `output_tokens`, `estimated_cost_usd`, `error`.
- `compliance-engine/app/cache.py` — thêm `scan_id` vào key cache `ai_rec`.
- `compliance-engine/app/recommender/prompts.py` — bổ sung `workload_context` thật và chỉ dẫn phạm vi EKS/Trivy/Kyverno cho `context_enriched` prompt.
- `compliance-engine/app/recommender/ai_recommender.py` — trích token (gồm thinking tokens), tính chi phí USD, retry backoff 429/503, và đổi `health_check()` sang metadata-only `models.get` + TTL cache.
- `compliance-engine/app/api/routes/recommendations.py` — persist `RecommendationRecord` (rule + AI + error), cache AI recommendation theo `scan_id`, thêm `/recommendations/records` và `/recommendations/export.csv`.
- `compliance-engine/app/api/routes/ai_analysis.py` — cache summary và remediation plan theo `scan_id`, lọc `batch-analyze` theo scan gần nhất và persist `RecommendationRecord`.
- `backstage/plugins/compliance-scorecard/src/api/ComplianceApi.ts`, `adapters.ts` — thêm trường tuỳ chọn `input_tokens`, `output_tokens`, `estimated_cost_usd` trên `AIRecommendation`.
- `compliance-engine/README.md` — cập nhật mô tả schema, telemetry CSV, cache `scan_id`, health 0-token và model mặc định.
- `docs/experiments/ai-rubric.md`, `docs/experiments/sample-findings-20.json` (mới) — tài liệu rubric 2 tầng và bộ 20 mẫu từ evidence thật.
- `compliance-engine/scripts/run_ai_rubric.py` (mới) — script chạy thực nghiệm rubric offline và giải mã bảng mù.
- `compliance-engine/tests/test_recommender/test_ai_tracking_cache_health.py`, `test_ai_rubric_script.py` (mới) — unit tests với Gemini giả lập.

## Kiểm chứng
- `pytest compliance-engine/tests/`: **198 passed**.
- `ruff check` trên toàn bộ file Chặng 2: **0 errors**.
- `scripts/check-placeholders.sh`: **4/4 OK**.
- Backstage WSL `yarn tsc` + `yarn contract:build` + `node scripts/contract-check.mjs`: **contract-check: OK**.

## Ghi chú / Vấn đề còn lại
- Chờ người dùng duyệt merge PR `feat/ai-recommender`, rồi chạy Chặng 3 (thực nghiệm rubric với Gemini thật: 20 mẫu × 2 chiến lược × 3 lặp = 120 calls).
