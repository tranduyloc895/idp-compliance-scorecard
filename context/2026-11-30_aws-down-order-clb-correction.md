# aws-down: xoá child trước root, bỏ cảnh báo NAT giả; đính chính về internal CLB

**Ngày:** 2026-11-30
**Thành phần:** other (scripts), docs
**Loại:** fix

## Mô tả

### Đính chính lỗi 6 của `context/2026-11-16_aws-lab-1-eks-first-run.md`
Log buổi trước ghi "không có Service LoadBalancer nào lúc down, internal CLB không được tạo". **Sai.** Evidence `docs/evidence/aws/20261116T044004Z-down/lb-before.txt` cho thấy `compliance/compliance-engine-internal` type LoadBalancer có hostname `internal-ad605f…us-east-1.elb.amazonaws.com` (tuổi 15 phút) → **internal Classic LB đã được tạo** qua cloud provider của EKS 1.35 với annotation `service.beta.kubernetes.io/aws-load-balancer-internal: "true"`, và bị xoá sạch ở bước 2 của aws-down (kiểm mồ côi trước/sau destroy không thấy ELB). Con số "0" bị đọc nhầm là output của lệnh đếm chuỗi secret trong log. Không cần sửa manifest.
→ Audit #24: phần **EKS → internal CLB đã kiểm chứng trên AWS**; phần Backstage EC2 gọi qua CLB **chưa kiểm** (chưa dựng `--with-backstage`, audit #22).

### aws-down.sh (lỗi 7, 8)
- **Thứ tự xoá Application** — buổi trước root kẹt hết `WAIT_TIMEOUT` 900s (child xoá xong sau ~3 phút; root có sync operation đang chờ app khác Healthy và vẫn bật auto-sync). Thứ tự mới:
  1a. root: `spec.syncPolicy=null` (tắt auto-sync) + xoá `/operation`;
  1b. xoá từng child (cascade nhờ finalizer), chờ tới khi chỉ còn root (timeout 900s → gỡ finalizer child còn kẹt);
  1c. xoá root, `ROOT_TIMEOUT` mặc định 120s rồi gỡ finalizer (root chỉ quản lý Application).
- **Kiểm mồ côi**: `orphans k8s` trước destroy chỉ xét ELB/ENI/EBS do Kubernetes tạo; `orphans all` sau destroy thêm NAT/EIP. Hết cảnh báo NAT giả.
- **lib.sh `tf_output`**: khi state rỗng, terraform in khung cảnh báo ra stdout → trước đây `vpc_id="╷..."`. Giờ chỉ trả giá trị khi lệnh thành công và không phải khung cảnh báo.

## Các file đã thay đổi
- `scripts/aws-down.sh`, `scripts/lib.sh`
- `docs/SETUP.md` (Troubleshooting), `context/2026-11-15_testable-rebuild-progress.md`, file này

## Ghi chú / Vấn đề còn lại
- Kiểm chứng: `bash -n`; `aws-down.sh --dry-run` trong WSL với AWS thật (không có cluster): bỏ qua bước 1–2, `plan -destroy` 02/01 "No changes", không mồ côi, `vpc_id=<none>`; `tf_output 04-oidc role_arn` vẫn trả ARN đúng. **Thứ tự xoá Application mới chưa chạy trên cluster** (chỉ kiểm ở lần aws-down tới).
- validate-local: bước terraform thỉnh thoảng FAIL do mạng (`tflint --init` tải plugin từ GitHub cùng lúc GitHub timeout); chạy lại pass.
