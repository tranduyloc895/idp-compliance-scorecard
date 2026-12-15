# Luồng D (buổi 6): dọn dẹp mặc định Backstage EC2 và kiểm tra placeholder trong bot commit

**Ngày:** 2026-12-15
**Thành phần:** infrastructure, docs, other
**Loại:** config

## Mô tả
Thực hiện phần dọn dẹp luồng D của buổi 6:
1. `scripts/aws-up.sh` đặt mặc định `TF_VAR_instance_type="${TF_VAR_instance_type:-t3.medium}"` trong `backstage_preflight` (lab 4 và 5 đều dùng `t3.medium`; giữ nguyên mặc định `t3.small` trong Terraform `05-backstage-ec2/variables.tf`). Cập nhật `docs/SETUP.md` tương ứng.
2. Thêm bước `bash scripts/check-placeholders.sh` ngay trước bước `git commit` trong job ghi GitOps của `.github/workflows/_build-push.yml` và `.github/workflows/ci-workload-b.yml`, vì bot commit có `[skip ci]` khiến `validate` trên `main` không chạy trên thay đổi do CI ghi (như đã gặp ở PR #21 với `workload-b-excellent/deployment.yaml`).

## Các file đã thay đổi
- `scripts/aws-up.sh` — đặt mặc định `TF_VAR_instance_type=t3.medium` và ghi vào log preflight.
- `docs/SETUP.md` — bỏ tiền tố `TF_VAR_instance_type=t3.medium` ở lệnh ví dụ và cập nhật ghi chú loại instance.
- `.github/workflows/_build-push.yml` — thêm bước `Check placeholders` trước khi bot commit ở job `gitops`.
- `.github/workflows/ci-workload-b.yml` — thêm bước `Check placeholders` trước khi bot commit ở job `gitops`.

## Ghi chú / Vấn đề còn lại
- Chờ duyệt và merge PR `chore/session6-cleanup`.

