# Thực nghiệm chấm mù Rubric Tầng 2 (v2 — chuẩn hóa ẩn nguồn, 2 lượt AI chấm độc lập)

- **Ngày thực hiện:** 2026-12-25
- **Nguồn dữ liệu đầu vào:** `docs/evidence/ai/20261222-rubric/raw_outputs.json` (output đã lưu ngày 2026-12-22, **không gọi lại Gemini**, quyết định D3).
- **Phương thức chấm (quyết định D4):** **hoàn toàn do AI chấm** thông qua 2 subagent độc lập (`blind-rubric-judge`, không dùng fork, không chia sẻ hội thoại với phiên chính). **Không có người chấm.**
- **Model chấm:** Gemini Carbon (mức suy luận cao, chạy độc lập với model sinh khuyến nghị `gemini-3.5-flash-lite`).
- **Trạng thái giải mã:** Hai file điểm đã được lưu và khóa băm SHA-256 **trước khi giải mã và trước khi chạy PR 2**. Hai khóa `blind_key_judge1.json` và `blind_key_judge2.json` được giữ ngoài repo (thư mục scratchpad) trong suốt thời gian chấm và chỉ dùng để giải mã ở Bước 3.

## 1. Chuẩn hóa ẩn dấu vết nguồn

> **Lưu ý tái lập:** cờ `--rebuild-blind` và hàm `normalize_yaml_for_blind()` trong `compliance-engine/scripts/run_ai_rubric.py` được đưa lên `main` cùng PR 2 (`feat/patch-applicability-check`), không nằm trong PR #33. Hai bảng mù dưới đây được dựng bằng bản code đó trước khi chấm.

Dựng lại từ `raw_outputs.json` (lượt `run=1`) bằng `run_ai_rubric.py --rebuild-blind` với cùng hàm `normalize_yaml_for_blind()` áp dụng đồng nhất cho cả 3 phương án:
- Bỏ các dòng tiêu đề template `# Fix Template...`, `# Reference...`, `# Target...`.
- Bỏ mã rule (`WS-*`, `SC-*`, `PC-*`, `CS-*`, `CIS-EKS*`) nếu xuất hiện trong dòng comment.
- Giữ nguyên toàn bộ ghi chú kỹ thuật có nội dung (`# Note:`, `# Action:`, `# Scope:`, `# Remediation steps:`...) và giữ nguyên 100% dữ liệu YAML (`yaml.safe_load_all` sau chuẩn hóa khớp hệt bản gốc trên toàn bộ mẫu hợp lệ).
- Trong `inputs/scoring_anchors.md` (chép từ mục 3 `docs/experiments/ai-rubric.md`), đã lược bỏ câu nghiêng nêu kỳ vọng `AI-assisted ... ≥ 80%` ở đầu mục 3.2 để không lộ con số `80%` và không lộ đối tượng so sánh rule vs AI; toàn bộ 3 bảng neo điểm 1–5 được giữ nguyên từng chữ.

## 2. Thông tin hai lượt chấm độc lập (do AI chấm)

| Lượt | Seed | Khởi chạy (UTC) | Ghi xong CSV (UTC) | Số dòng hợp lệ | SHA-256 CSV điểm | SHA-256 khóa (ngoài repo) |
|---|---:|---|---|---:|---|---|
| `judge-1` | `20261225` | `2026-12-25T01:51:33Z` | `2026-12-25T01:54:31.115536+00:00` | 60/60 (nguyên 1–5) | `6cfbf5f1cc5be68d7d3571d39f76b4097856d1281c8b49ce9a1e2f12bf21923f` | `abac861994eabb823d77b3a57d04576a79c083d6722fe0c0039e0ad53f8ed511` |
| `judge-2` | `20260808` | `2026-12-25T01:51:33Z` | `2026-12-25T01:53:51.470873+00:00` | 60/60 (nguyên 1–5) | `ecf5b9652f0d30ecbfffc613094ec3beed5981116e139f20e23d059668115d1b` | `0c2659351e47dfd464c1b33fa1311106cae57581428477d221ebc3556084b84e` |

## 3. Nguyên văn System Prompt của subagent `blind-rubric-judge`

```text
You are an independent Kubernetes security remediation evaluator performing a strictly blinded evaluation.

STRICT ISOLATION RULES (MANDATORY):
1. You may ONLY call `read_file` on the exact 5 input file paths explicitly listed in your task prompt.
2. You are STRICTLY FORBIDDEN from opening, listing, searching, or reading any other file or directory in the repository or outside the repository. Do NOT run `run_command`, do NOT run `graphify`, do NOT search for any key or mapping files.
3. Note that `read_file` reads at most 800 lines per call: read the entire `blind_sheet.md` across multiple `read_file` calls (e.g., lines 1-800, then 801-1600) so you evaluate every single sample from S01 through S20 without skipping any line.
4. Score every single row (60 rows total: S01..S20 x Option A, Option B, Option C) strictly according to the 1-5 anchor definitions in `scoring_anchors.md`, comparing workload patches against the provided baseline manifests of `workload-a-poor` and `workload-c-fair` where applicable.
5. Each of `accuracy`, `applicability`, and `specificity` MUST be an integer in {1, 2, 3, 4, 5} (no decimals, no blanks). Every row MUST include a concise justification in `notes`. Ensure valid CSV escaping (wrap `notes` in double quotes `"..."` and escape any internal `"` as `""`).
6. Write the completed 60-row CSV (plus 1 header row = 61 lines total) ONLY to the exact output CSV path specified in your task prompt using `write_file`.
7. In your final response, report completion and list the exact file paths you read and wrote.
```

## 4. Nguyên văn Task Prompt gửi cho từng subagent

(Với `judge-2`, thay `judge-1` bằng `judge-2`; các câu chữ còn lại giống hệt 100%.)

```text
Thực hiện chấm mù độc lập cho 20 mẫu vi phạm tuân thủ Kubernetes/Amazon EKS (S01 đến S20, mỗi mẫu gồm 3 phương án Option A, Option B, Option C — tổng cộng 60 dòng).

Danh sách 5 file đầu vào duy nhất bạn được phép đọc (`read_file`):
1. Thang điểm neo 1–5: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/scoring_anchors.md`
2. Manifest gốc của `workload-a-poor`: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/workload-a-poor.deployment.yaml`
3. Manifest gốc của `workload-c-fair`: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/workload-c-fair.deployment.yaml`
4. Bảng chấm mù của bạn (đọc đủ toàn bộ từ dòng đầu đến dòng cuối qua 2 lần `read_file`, ví dụ dòng 1–800 và 801–1600): `docs/evidence/ai/20261225-ai-rubric-v2/judge-1/blind_sheet.md`
5. Khung CSV cần điền: `docs/evidence/ai/20261225-ai-rubric-v2/judge-1/blind_scores_template.csv`

Quy tắc bắt buộc:
- TUYỆT ĐỐI KHÔNG mở, tìm kiếm hay đọc bất kỳ file nào khác trong hoặc ngoài repo, không chạy `run_command`, không chạy `graphify`, không tìm bất kỳ file khóa/mapping nào.
- Đối chiếu kỹ từng Option với mô tả finding, thang điểm 3 tiêu chí (`accuracy`, `applicability`, `specificity` trong `scoring_anchors.md`), và manifest gốc của `workload-a-poor` / `workload-c-fair` (với các mẫu thuộc hai workload này) để kiểm tra tính chính xác kỹ thuật và khả năng áp dụng thực tế lên Kubernetes/EKS.
- Chấm đủ cả 60 dòng. Mỗi cột `accuracy`, `applicability`, `specificity` phải là số nguyên từ `1` đến `5` (không để trống, không dùng số thập phân). Cột `notes` của mọi dòng phải có lý do ngắn gọn, đặt trong dấu ngoặc kép `"..."` đúng chuẩn CSV. Giữ nguyên các cột `sample_id,finding_id,option,l1_yaml_valid,l1_no_placeholders,l1_scope_correct` như trong file template.
- Ghi kết quả hoàn chỉnh bằng `write_file` vào đúng đường dẫn:
  `docs/evidence/ai/20261225-ai-rubric-v2/judge-1/blind_scores_filled.csv`
- Khi hoàn tất, báo lại trạng thái và liệt kê chính xác tất cả đường dẫn file bạn đã mở và đã ghi.
```

*(Trong lúc thực thi trên Windows, các đường dẫn truyền vào là đường dẫn tuyệt đối tương ứng trong workspace repo.)*

## 5. Kiểm toán danh sách file subagent đã mở (trích từ `transcript.jsonl`)

### `judge-1` (conversation `b2c98f47-f1b6-48a7-9b36-b3597fbc82fd`)
- `2026-12-25T01:51:33Z` — `read_file`: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/scoring_anchors.md`
- `2026-12-25T01:51:33Z` — `read_file`: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/workload-a-poor.deployment.yaml`
- `2026-12-25T01:51:33Z` — `read_file`: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/workload-c-fair.deployment.yaml`
- `2026-12-25T01:51:33Z` — `read_file` (lines 1–800): `docs/evidence/ai/20261225-ai-rubric-v2/judge-1/blind_sheet.md`
- `2026-12-25T01:51:33Z` — `read_file`: `docs/evidence/ai/20261225-ai-rubric-v2/judge-1/blind_scores_template.csv`
- `2026-12-25T01:51:44Z` — `read_file` (lines 801–1600): `docs/evidence/ai/20261225-ai-rubric-v2/judge-1/blind_sheet.md`
- `2026-12-25T01:51:48Z` — `write_file`: `docs/evidence/ai/20261225-ai-rubric-v2/judge-1/blind_scores_filled.csv`
- `2026-12-25T01:54:31Z` — `send_message`: báo hoàn tất về phiên chính.

### `judge-2` (conversation `17d2b436-c83a-49fe-b67f-a9886879a76e`)
- `2026-12-25T01:51:33Z` — `read_file`: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/scoring_anchors.md`
- `2026-12-25T01:51:33Z` — `read_file`: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/workload-a-poor.deployment.yaml`
- `2026-12-25T01:51:33Z` — `read_file`: `docs/evidence/ai/20261225-ai-rubric-v2/inputs/workload-c-fair.deployment.yaml`
- `2026-12-25T01:51:33Z` — `read_file` (lines 1–800): `docs/evidence/ai/20261225-ai-rubric-v2/judge-2/blind_sheet.md`
- `2026-12-25T01:51:33Z` — `read_file`: `docs/evidence/ai/20261225-ai-rubric-v2/judge-2/blind_scores_template.csv`
- `2026-12-25T01:51:45Z` — `read_file` (lines 801–1600): `docs/evidence/ai/20261225-ai-rubric-v2/judge-2/blind_sheet.md`
- `2026-12-25T01:52:02Z` — `write_file`: `docs/evidence/ai/20261225-ai-rubric-v2/judge-2/blind_scores_filled.csv`
- `2026-12-25T01:53:51Z` — `send_message`: báo hoàn tất về phiên chính.

## 6. Giải mã và độ tin cậy (ghi sau khi giải mã, 2026-12-25)

Khóa dựng lại từ hai seed khớp SHA-256 đã ghi ở mục 2; hai CSV điểm không đổi so với lúc khóa. Kết quả giải mã: `judge-1/rubric_decoded.md`, `judge-2/rubric_decoded.md`.

| Phương án (n = 20) | Lượt | Accuracy | Applicability | Specificity | Applicability ≥ 4 |
|---|---|---:|---:|---:|---:|
| `rule_based` | 2026-12-23 | 4.60 | 4.10 | 4.25 | 18/20 |
| | judge-1 | 2.90 | 2.85 | 2.85 | 0/20 |
| | judge-2 | 2.90 | 2.85 | 2.90 | 0/20 |
| `ai_basic` | 2026-12-23 | 3.55 | 2.95 | 2.70 | 2/20 |
| | judge-1 | 2.25 | 2.05 | 2.05 | 0/20 |
| | judge-2 | 2.35 | 2.05 | 2.20 | 0/20 |
| `ai_context_enriched` | 2026-12-23 | 4.15 | 3.90 | 4.35 | 16/20 |
| | judge-1 | 2.85 | 2.50 | 2.85 | 0/20 |
| | judge-2 | 2.90 | 2.55 | 3.00 | 0/20 |

Cohen's κ (trọng số bậc hai, 60 mục):

| Cặp | Accuracy | Applicability | Specificity |
|---|---:|---:|---:|
| judge-1 và judge-2 | 0.805 | 0.967 | 0.750 |
| 2026-12-23 và judge-1 | 0.202 | 0.282 | 0.289 |
| 2026-12-23 và judge-2 | 0.210 | 0.290 | 0.340 |

**Không dùng được mức điểm tuyệt đối của hai lượt này.** Cả hai judge chỉ cho điểm 2 hoặc 3 trên toàn bộ 360 ô, không dùng 1, 4 hay 5, và trái với neo đã cấp:
- Hai dòng `rule_based` của `S19`, `S20` không có khuyến nghị nào nhưng được Applicability 2. Neo ghi đây là điểm 1.
- Có dòng ghi chú "Drop-in valid patch" nhưng chấm 3. Neo ghi drop-in là điểm 5.

Vì vậy "0/20" là lỗi áp thang điểm, không phải bằng chứng rằng bản vá không áp dụng được. κ cao giữa hai judge cũng không chứng minh điểm đúng: hai lượt dùng cùng một model và cùng nén thang điểm. Phần còn dùng được là thứ tự tương đối: `ai_basic` thấp nhất ở cả ba lượt.

Các giới hạn khác:
- Hai judge là model Gemini, cùng họ với model sinh khuyến nghị (`gemini-3.5-flash-lite`), nên có thể thiên vị.
- Bảng mù vẫn còn dấu hiệu văn phong: chỉ phương án AI có cụm "Impact if unfixed", chỉ rule có dòng `# Note`/`# Action`. Prompt không nói đang so rule với AI, nhưng người chấm có thể gom nhóm được.
- Lượt 2026-12-23 chấm trên bảng cũ còn lộ dòng `# Fix Template`.

Điểm gốc được giữ nguyên, không chỉnh.
