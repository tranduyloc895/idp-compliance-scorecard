# Đo khả năng áp dụng thật của bản vá và đánh giá lại chấm mù Rubric v2

**Ngày:** 2026-12-25
**Thành phần:** compliance-engine, docs
**Loại:** experiment, test

## Mô tả

Hoàn thành PR 2, Bước 3 và Bước 4 của Buổi 8 (audit 5.4, 5.5).

- Đo 63 bản vá đã lưu của 9 mẫu Kyverno trên `kind`, qua 4 bước tới khi Pod chạy ổn định. Lượt sinh 1: rule 4/9, `ai_context_enriched` 3/9, `ai_basic` 0/9. Chạy hai lần, 63/63 kết luận giống nhau.
- Kỳ vọng AI áp dụng được ≥ 80% không đạt trên tập này. Số 80% cũ là điểm do AI chấm; trên cùng 9 mẫu, 9/16 bản vá được chấm ≥ 4 không dùng được khi áp thật.
- Giải mã hai lượt chấm mù v2: cả hai chỉ cho 2 hoặc 3 điểm, trái neo, nên không dùng mức điểm tuyệt đối. Điểm gốc giữ nguyên.
- Ghi giới hạn NetworkPolicy và điểm của workload C vào README của engine.

## Các file đã thay đổi

- `compliance-engine/scripts/check_patch_applicability.py`, `tests/test_recommender/test_patch_applicability_script.py`, `.github/workflows/exp-patch-applicability.yml` (mới, PR #34)
- `compliance-engine/scripts/run_ai_rubric.py`, `tests/test_recommender/test_ai_rubric_script.py` — `--rebuild-blind` (PR #34)
- `docs/evidence/ai/20261225-patch-applicability/**` (mới), `docs/evidence/ai/20261225-ai-rubric-v2/**` — giải mã và độ tin cậy
- `docs/experiments/ai-rubric.md`, `compliance-engine/README.md`, `context/2026-11-15_testable-rebuild-progress.md`

## Ghi chú / Vấn đề còn lại

- Lỗi đã xác nhận, chưa sửa (PR 3 nếu người dùng đồng ý): AI đổi `spec.selector`; AI bịa image tag; rule `SC-001` sinh `:pinned`; rule `WS-003` mount sai chỗ cho nginx; rule `PC-003` đặt cổng 8080 cố định.
- Chưa có điểm Accuracy và Specificity đáng tin: lượt cũ chấm trên bảng lộ nguồn, lượt mới sai thang.
