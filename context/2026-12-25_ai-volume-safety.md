# Chặn bản vá AI có thể tách dữ liệu khỏi Pod

**Ngày:** 2026-12-25
**Thành phần:** compliance-engine
**Loại:** fix

## Mô tả

Sửa lỗi mới phát hiện ở thực nghiệm v2 (audit 5.4): AI đề xuất thay PVC của redis và dynamodb bằng `emptyDir`, và bịa tên PVC cho mariadb, vì ngữ cảnh chỉ có tên volume.

- Ngữ cảnh gửi AI có thêm loại volume và `claimName`.
- Prompt `context_enriched` phiên bản 3: cấm định nghĩa lại volume đang có và cấm mount đè lên đường dẫn đang dùng.
- **Chốt chặn trong code**, không phụ thuộc prompt: bản vá đổi nguồn của volume đang có, hoặc mount volume khác lên `mountPath` đang dùng, được trả về dạng comment kèm lý do. Trường hợp mount đè được API chấp nhận nên phải chặn ở engine.

Kiểm trên output đã lưu của thực nghiệm v2: bắt đúng 7 bản vá (`H04` ×3, `H22` ×2, `H16` ×2), không báo nhầm bản vá nào của `H04`, `H10`, `H16`, `H22` (cả rule và AI).

## Các file đã thay đổi

- `compliance-engine/app/collector/workloads.py`, `app/recommender/{ai_recommender,prompts}.py`, `pyproject.toml` (khai báo `pyyaml`, trước đây có gián tiếp qua `kubernetes-asyncio`)
- `compliance-engine/tests/test_recommender/test_workload_context.py`

## Ghi chú / Vấn đề còn lại

- **Phiên bản 3 chưa đo lại tỷ lệ áp dụng được.** Số báo cáo vẫn là phiên bản 2 (`docs/evidence/ai/20261225-patch-v2/`).
- Chốt chặn chỉ hoạt động khi engine đọc được spec của workload; `ai_basic` cũng được kiểm nếu finding có spec.
- `docs/experiments/sample-findings-patch-v2.json` giữ nguyên dạng cũ (volume chỉ có tên) vì là đầu vào của thực nghiệm v2.
- `validate` trên `main` sau PR #34 đỏ ở bước kiểm image: `ecr-public.aws.com/docker/library/redis:8.6.4-alpine` bị báo thiếu. Lỗi tạm thời đã biết của registry, bước này xanh ở PR #35.
