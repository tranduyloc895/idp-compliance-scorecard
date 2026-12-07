# Chuẩn bị buổi "điểm số đáng tin": prompt mới và cập nhật trạng thái trong CLAUDE.md

**Ngày:** 2026-12-07
**Thành phần:** docs
**Loại:** docs

## Mô tả
Sau buổi Backstage 2, người dùng yêu cầu chuẩn bị cho buổi sau. Chủ đề được chọn theo thứ tự ưu tiên ở mục 7 của audit (dữ liệu điểm đáng tin trước, AI sau): cách chấm miền Supply Chain, collector thử lại khi 429, hiển thị scan không hợp lệ trên dashboard.

### Tìm hiểu trước khi viết prompt (chỉ đọc code và evidence)
- `compliance-engine/app/scorer/engine.py`, `_calculate_domain_score`: `base = passed / total × 100`, trừ 15 cho mỗi FAIL Critical và 5 cho mỗi FAIL High (trần 50, `weights.py`).
- Trivy nằm trong `FAILURE_ONLY_SOURCES`: mỗi CVE là một FAIL, không có PASS. Miền Supply Chain vì vậy có `base` gần 0 với mọi image có vài chục CVE. Đây là nguyên nhân Supply Chain bằng 0 ở cluster và cả ba workload trong lab 2026-12-07.
- Image của workload B (`nginxinc/nginx-unprivileged:1.27.0`) có 279 CVE, 14 Critical; image của A (`nginx:latest`) có 26 CVE, tất cả mức `info`. Tên gọi "excellent" của B không khớp dữ liệu supply chain.
- Trong findings Trivy của scan 1 không có mức `low`, còn `info` rất nhiều: cần kiểm cách normalizer ánh xạ mức nghiêm trọng của Trivy. Chưa đọc code normalizer.
- File `findings-workload-b-excellent-trivy.json` trong evidence smoke bị cắt ở 200 trên 279 finding (`limit=200`).

Chưa sửa code nào. Công thức chấm điểm là phương pháp của khóa luận, để người dùng chọn ở đầu buổi sau.

### CLAUDE.md
Mục "Trạng thái dự án" còn ghi hệ thống chưa từng được triển khai và SETUP chưa khớp code. Đã viết lại theo trạng thái sau bốn buổi lab. Các dòng đã lỗi thời khác cũng được sửa: `backstage/` đã có `packages/app` và `packages/backend`; workflow nằm ở `.github/workflows/` của repo; `build-backend` trong `pyproject.toml` đã là `setuptools.build_meta` (audit #13); pytest chạy được trong CI; contract 5.1 và ngữ nghĩa điểm 5.2 đã sửa. Thêm quy tắc repo public và "CI xanh chưa đủ cho Backstage".

## Các file đã thay đổi
- `docs/plans/scoring-session-prompt.md` (mới): prompt mở đầu buổi sau.
- `CLAUDE.md`: mục trạng thái, cấu trúc repo, lệnh thường dùng, quy tắc làm việc. File này bị git ignore (`.gitignore` dòng 57), nên thay đổi chỉ có trên máy local và **không** nằm trong commit `7d5fd06`, dù message của commit có nhắc tới.
- `context/2026-11-15_testable-rebuild-progress.md`: mục "Bước tiếp theo (cập nhật 2026-12-07)".

## Ghi chú / Vấn đề còn lại
- Phiên này có đề xuất một session riêng cho việc collector thử lại khi 429 (`kyverno-429-retry`); người dùng chưa khởi động. Prompt buổi sau yêu cầu kiểm nhánh và PR trước khi làm để không trùng.
- Câu "pytest chạy được" trong `CLAUDE.md` dựa trên job `pytest` của `validate` đang xanh trên `main`; phiên này không chạy pytest trên máy.
- Account id trong 29 file đã commit từ các buổi trước: người dùng chưa quyết định.
