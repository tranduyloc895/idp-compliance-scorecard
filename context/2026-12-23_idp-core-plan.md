# Đối chiếu bảng tiến độ và lập plan hoàn tất IDP Core

**Ngày:** 2026-12-23
**Thành phần:** docs
**Loại:** docs

## Mô tả
Đối chiếu bảng tiến độ 7 hạng mục (do antigravity lập) với đề cương, code và evidence lab 6, rồi lập plan cho hạng mục 3 (IDP Core). Chưa sửa code.

Kết quả chính:
- Hạng mục 3 thiếu một đầu việc so với đề cương 4.1.3: plugin Argo CD và GitHub chưa cài. Link catalog trỏ tới hai repo không tồn tại.
- Template `new-microservice` hiện tại nếu chạy sẽ mở PR ghi đè `README.md` gốc monorepo (`publish:github:pull-request` không có `sourcePath`).
- AI summary (`ai_recommender.py`, `[:10]`) lấy 10 finding FAIL đầu tiên, không sắp theo mức độ, và đếm Critical/High chỉ trên 10 finding đó. Lab 6: cluster có 21 check Critical FAIL nhưng summary ghi `risk_level: moderate`, ưu tiên toàn MEDIUM.
- `trivy-401-check.txt` ghi 12 dòng "401": đều là dương tính giả, khớp chuỗi trong account id `602401143452` của AWS. Không có lỗi 401 thật.

## Các file đã thay đổi
- `docs/plans/idp-core-completion.md` (mới).
- `context/2026-12-23_idp-core-plan.md` (mới).

## Ghi chú / Vấn đề còn lại
- File plan gộp cả prompt, bối cảnh, quy tắc và mẫu báo cáo để giao cho antigravity. Năm quyết định D1–D5 có hiệu lực khi người dùng dán prompt trong file.
- `aws-down.sh` của lab 6 xong lúc 04:20Z, không còn tài nguyên lab. Evidence lab 6 và bản sửa local của `workload-a-poor/deployment.yaml` chưa được xử lý: xem Bước 0 của plan.
