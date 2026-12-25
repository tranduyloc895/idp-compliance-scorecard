# Sửa đầu vào/đầu ra AI Summary, Remediation Plan, Batch Analyze và chấm mù Rubric v2

**Ngày:** 2026-12-25
**Thành phần:** compliance-engine | backstage | docs
**Loại:** fix, test, experiment

## Mô tả

Thực hiện **Bước 0** và **PR 1 (`fix/ai-summary-inputs`)** của kế hoạch Buổi 8 (`docs/plans/session-8-ai-hardening-lab-8.md`), xử lý phần còn lại của **audit mục 5.4** (quyết định D1–D6):

1. **Bước 0 — Dọn ghi chú cũ & chấm mù Rubric Tầng 2 bản v2 (do AI chấm 100%, không có người chấm):**
   - Cập nhật ghi chú `demo`/`live` đã gỡ qua PR #32 (còn 8 repo ECR lớp nền) trong `CLAUDE.md` và dòng `#27` của `context/2026-11-15_testable-rebuild-progress.md`; xác nhận 4 nhánh remote còn sót (`chore/cleanup-golden-demo-live`, `feat/ai-recommender`, `feat/ai-rules`, `golden/live`) đều đã `MERGED` (#32, #25, #24, #31 — chờ người dùng xác nhận trước khi xoá).
   - Dựng lại 2 bảng chấm mù độc lập từ `docs/evidence/ai/20261222-rubric/raw_outputs.json` (**không gọi Gemini**, D3) với phép chuẩn hoá YAML đồng nhất cho cả 3 phương án (bỏ dòng `# Fix Template`, `# Reference`, `# Target` và mã rule `WS-/SC-/PC-/CS-/CIS-EKS`, giữ nguyên ghi chú kỹ thuật và cấu trúc YAML) trên hai seed mới (`20261225` và `20260808`), khoá giữ ở scratchpad ngoài repo. (Phần mở rộng `--rebuild-blind` của `run_ai_rubric.py` được tách để đi cùng PR 2 đúng theo plan.)
   - Chạy 2 subagent độc lập (`blind-rubric-judge`, model Gemini Carbon mức suy luận cao, không fork, kiểm toán `transcript.jsonl` xác nhận chỉ đọc đúng 5 file được cấp) chấm đủ 60/60 dòng mỗi bảng, lưu tại `docs/evidence/ai/20261225-ai-rubric-v2/` trước khi giải mã và trước PR 2.

2. **PR 1 (`fix/ai-summary-inputs`) — Chuẩn hoá nguồn dữ liệu và hợp đồng API cho AI Summary & Remediation Plan:**
   - **Chọn scan toàn cụm dùng chung (D1):** hàm `_get_latest_completed_cluster_scan_id` luôn chọn scan hoàn thành mới nhất có `scans.namespace_filter IS NULL`, lấy finding và điểm `scope=cluster` từ cùng `scan_id` đó (kể cả khi có scan lẻ theo namespace mới hơn). Trả HTTP `404` với thông báo rõ khi chưa có scan toàn cụm. Sửa cùng lỗi cho `POST /api/v1/ai/batch-analyze` khi không truyền `scan_id`.
   - **Đếm đúng trên `finding_type=check` và gộp theo policy/check:** đếm `Critical/High/Medium/Low` trên toàn bộ FAIL `finding_type=check` của scan (khớp `/scores`, không cộng CVE `vulnerability`). Hàm dùng chung `prepare_grouped_failed_checks` xếp ổn định `Critical → High → Medium → Low` và gộp các finding cùng policy/check thành 1 dòng kèm số workload bị ảnh hưởng, tên workload và namespace (87 workload lặp một policy không đẩy policy khác ra khỏi prompt).
   - **Server tự tính metadata & lọc output (D2):** bỏ `generated_at` và `trend_prediction` khỏi schema gửi Gemini (`AISummaryGeminiSchema`, `RemediationPlanGeminiSchema`); server tự gán `generated_at` (UTC) và tính `trend_prediction` từ 2 scan toàn cụm hợp lệ gần nhất (`null` khi chưa đủ dữ liệu). Xử lý scan `valid=false` giống `/scores` và đưa `coverage` vào prompt. Đưa `severity` về chữ thường, loại bỏ `finding_id` không có trong đầu vào và ghi log cảnh báo số lượng đã loại.
   - **Cache & hợp đồng Backstage:** đổi tiền tố Redis cache sang `ai:v2:summary:scan:{scan_id}` và `ai:v2:remediation-plan:scan:{scan_id}`; cập nhật `ComplianceApi.ts`, `adapters.ts`, `ComplianceClient.ts`, `AISummaryPanel.tsx` (hiển thị rõ `Phạm vi: toàn cụm (cluster-wide) · Scan #<id>`, ẩn trend khi `null`, hiện cảnh báo `Invalid scan · coverage` khi `valid=false`, chuẩn hoá icon `severity` chữ thường) và `scripts/contract-check.mjs`.

## Các file đã thay đổi

- `compliance-engine/app/models/ai_summary.py` — bổ sung `scan_id`, `scope="cluster"`, `valid`, `coverage`, cho phép `trend_prediction=None`.
- `compliance-engine/app/recommender/prompts.py` — đưa `scan_id`, `valid`/`coverage` vào prompt summary & remediation plan, xử lý `valid=false` không báo điểm bán phần làm điểm cụm, bỏ yêu cầu model đoán `trend_prediction`.
- `compliance-engine/app/recommender/ai_recommender.py` — tách `AISummaryGeminiSchema` / `RemediationPlanGeminiSchema`, thêm `prepare_grouped_failed_checks`, chuẩn hoá `severity` chữ thường và lọc `finding_id` bịa kèm log cảnh báo.
- `compliance-engine/app/api/routes/ai_analysis.py` — dùng chung `_get_latest_completed_cluster_scan_id`, `_load_cluster_score_for_scan`, `_compute_cluster_trend`, đổi cache prefix sang `ai:v2:*`, sửa `batch-analyze` khi thiếu `scan_id`.
- `compliance-engine/tests/test_recommender/test_ai_summary_hardening.py` (mới) — 5 bài test hồi quy (viết đỏ trước khi sửa) phủ toàn bộ kịch bản lỗi Mục 1.1.
- `compliance-engine/tests/test_api/test_ai_analysis.py`, `tests/test_recommender/test_ai_summary.py`, `tests/test_recommender/test_ai_tracking_cache_health.py` — cập nhật mock theo helper chọn scan cụm và prefix cache `ai:v2:*`.
- `backstage/plugins/compliance-scorecard/src/api/ComplianceApi.ts`, `adapters.ts`, `ComplianceClient.ts` — cập nhật kiểu và adapter cho `AISummaryResponse` & `RemediationPlanResponse`.
- `backstage/plugins/compliance-scorecard/src/components/AISummaryPanel/AISummaryPanel.tsx`, `AISummaryPanel.test.tsx` (mới), `CompliancePage/CompliancePage.tsx` — hiển thị `scan_id` + phạm vi `"toàn cụm"`, ẩn trend `null`, cảnh báo `valid=false`, chuẩn hoá icon `severity` và thêm Jest unit tests.
- `scripts/contract-check.mjs` — kiểm tra hợp đồng adapter `toAISummaryResponse` và `toRemediationPlanResponse`.
- `docs/evidence/ai/20261225-ai-rubric-v2/**` — 2 bảng mù chuẩn hoá, 2 CSV điểm do 2 subagent AI chấm độc lập, và biên bản kiểm toán `README.md` / `judging_metadata.json`.
- `CLAUDE.md`, `context/2026-11-15_testable-rebuild-progress.md` — cập nhật ghi chú `demo`/`live` đã gỡ (8 repo ECR).

## Ghi chú / Vấn đề còn lại

- **PR #33 đã squash-merge thành `f204c50`** (2026-12-25T02:27:07Z, CI `validate` 34/34 xanh; nhánh `fix/ai-summary-inputs` đã xoá). Merge này kích hoạt `CI — compliance-engine` và `CI — backstage` để build image mới cho Lab 8 (kiểm kết quả ở bước sau).
- Nhánh remote: đã xoá `feat/ai-recommender` (PR #25) và `feat/ai-rules` (PR #24). `chore/cleanup-golden-demo-live` (PR #32) và `golden/live` (PR #31) đã bị xoá từ lúc merge, chỉ còn ref cũ ở máy local (đã `git fetch --prune`). Remote chỉ còn `main`.
- Cờ `--rebuild-blind` và hàm `normalize_yaml_for_blind()` của `run_ai_rubric.py` **chưa nằm trên `main`**: đã tách khỏi PR 1 và sẽ đi cùng PR 2 (`feat/patch-applicability-check`) đúng theo plan. Hai bảng mù trong `docs/evidence/ai/20261225-ai-rubric-v2/` được dựng bằng bản code đó.
- Kiểm chứng trực tiếp AI Summary & Remediation Plan với Gemini thật trên EKS sẽ thực hiện ở Bước 5 (Lab 8).

