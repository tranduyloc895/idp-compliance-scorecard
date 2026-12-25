# Đo khách quan khả năng áp dụng của bản vá (2026-12-25)

Áp thật các bản vá **đã lưu** của thực nghiệm 2026-12-22 lên cluster `kind`. Không gọi Gemini, không dùng AWS.

- **Script:** `compliance-engine/scripts/check_patch_applicability.py`, workflow `exp-patch-applicability` (PR #34).
- **Môi trường:** Kubernetes v1.35.8 (cùng minor với EKS 1.35 của lab), Kyverno CLI 1.19.2, 8 policy của repo.
- **Lượt chính:** run [51711836827](https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/51711836827), commit `0277afe`. Kết quả ở thư mục này.
- **Lượt lặp lại:** run [51710741363](https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/51710741363), commit `bb0e33a`, lưu ở `run-1/`. **63/63 bản vá cho cùng kết luận và cùng bước trượt.**
- **Image của workload A:** `nginx:latest@sha256:d7651a0bea49...`, trùng digest của lab 6 và lab 7.

## Định nghĩa (chốt trước lần chạy đầu)

"Áp dụng được" = qua cả bốn bước: YAML đọc được; API server nhận; policy mục tiêu hết vi phạm và không policy nào đang pass bị hỏng; Pod Ready và không restart trong 60 giây.

## Kết quả chính (lượt sinh 1, n = 9 mẫu Kyverno)

| Phương án | Đọc được | API nhận | Hết vi phạm | Áp dụng được | Wilson 95% |
|---|---:|---:|---:|---:|---:|
| `rule_based` | 9 | 9 | 9 | **4/9 (44,4%)** | 18,9–73,3% |
| `ai_context_enriched` | 8 | 6 | 6 | **3/9 (33,3%)** | 12,1–64,6% |
| `ai_basic` | 9 | 4 | 1 | **0/9 (0%)** | 0–29,9% |

Tính cả ba lượt sinh của AI: `ai_context_enriched` 9/27, `ai_basic` 0/27. Từng bản vá ở `summary.md`.

**Kỳ vọng ≥ 80% của đề cương không đạt trên tập đo này.** Khoảng tin cậy của `rule_based` và `ai_context_enriched` chồng lên nhau, nên n = 9 chưa đủ để kết luận rule tốt hơn AI. `ai_basic` kém `rule_based` ở mọi bước từ API trở đi.

## Vì sao trượt

| Nguyên nhân | Phương án | Mẫu |
|---|---|---|
| Đổi `spec.selector` (trường không sửa được) | AI | `S03` lượt 3, `S05` lượt 1, `S06` lượt 2, `S07` cả 3 lượt (enriched); `S07` (basic) |
| Sai tên container nên API hiểu là thêm container mới thiếu image | `ai_basic` | `S01`, `S02`, `S04`, `S05`, `S08`, `S09` |
| API nhận nhưng container `app` không đổi, nên vẫn vi phạm (mảnh YAML đặt sai cấp, hoặc thêm một container khác) | `ai_basic` | `S02`, `S03`, `S05`, `S06`, `S08` (một số lượt) |
| YAML lỗi do ký tự tab | `ai_context_enriched` | `S06` lượt 1 |
| Image tag không tồn tại (`nginx:pinned`, `my-registry/my-app:v1.0.0`) | rule, `ai_basic` | `S03` |
| `nginx:latest` cần root và `CHOWN`: chạy UID 1000 hoặc bỏ mọi capability thì không khởi động | rule, enriched | `S01`, `S02` |
| `readOnlyRootFilesystem` nhưng thiếu hoặc sai chỗ mount ghi được | rule (`S04`), enriched (`S04` lượt 2, 3; `S09`) | |
| Probe trỏ cổng 8080, container nghe cổng 80 | rule, `ai_basic` lượt 2 | `S06` |

`S01` và `S02` không thể đạt nếu chỉ sửa cấu hình mà không đổi image. Rule có ghi chú cảnh báo cho `S01`, `S02`, `S04`, `S06` nhưng YAML đi kèm vẫn không chạy được.

## So với điểm AI chấm ngày 2026-12-23 (cùng 9 mẫu, lượt 1)

| Phương án | AI chấm Applicability ≥ 4 | Áp dụng được khi đo thật |
|---|---:|---:|
| `rule_based` | 9/9 | 4/9 |
| `ai_context_enriched` | 7/9 | 3/9 |
| `ai_basic` | 0/9 | 0/9 |

Trong 16 bản vá được AI chấm ≥ 4, có 9 bản vá không dùng được. Giám khảo AI chỉ đọc YAML nên bỏ sót lỗi chỉ lộ ra khi chạy. Không có trường hợp ngược lại.

## Image tag trong bản vá Trivy (`S10`–`S15`), báo riêng

Tag tồn tại trên registry: `rule_based` 0/6 (luôn sinh `:patched`, ý là tag của bản tự build), `ai_basic` 16/18, `ai_context_enriched` 4/18. Phương án có ngữ cảnh bịa tag nhiều hơn, ví dụ ghép phiên bản gói `2.41-12` thành tag của nginx. Tag tồn tại không có nghĩa là hết CVE; điều này chưa đo.

## Hạn chế

- Chỉ 9 mẫu trên 2 workload, đều là nginx. Không đo kube-bench (`S16`–`S18`, `S20`) và `S19`.
- `ai_basic` thường trả về mảnh YAML; kỹ sư có thể tự ghép vào đúng chỗ. Phép đo chỉ tính bản vá áp được nguyên trạng.
- Pod Ready không chứng minh ứng dụng đúng chức năng.
- Một số ca trượt không lấy được log container (ghi `unable to retrieve container logs`). Nguyên nhân của `S09` suy ra từ manifest, chưa có log xác nhận.
