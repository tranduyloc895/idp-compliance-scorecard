# Buổi Backstage 2: lần đầu dựng EKS + EC2 Backstage với AWS thật, ba lỗi tìm được

**Ngày:** 2026-12-07
**Thành phần:** backstage, infrastructure, other (scripts)
**Loại:** fix

## Mô tả
Làm theo `docs/plans/backstage-session-2-prompt.md` (giai đoạn C). Chạy `aws-up.sh --yes --with-backstage` lần đầu với AWS thật, `TF_VAR_instance_type=t3.medium` (người dùng chốt; mặc định trong code là `t3.small`). Làm tiếp #24 (EC2 → engine) và #23 (một port 7007) từ audit.

### Kết quả dựng
- `01-network`: 19 added. `02-cluster-eks`: lần 1 lỗi (xem lỗi 1), lần 2 thêm 3 resource. `05-backstage-ec2`: 9 added ngay lần apply đầu tiên.
- 22 Argo CD Application Synced/Healthy sau khoảng 7 phút chờ. `smoke.sh` PASS 15/15, scan 1 hợp lệ, A < C < B.
- Backstage readiness 200 sau 2 phút 15 giây kể từ khi apply `05-backstage-ec2` xong (userdata chạy trọn: swap, Docker, compose, ECR login, pull image, `.env` từ SSM).
- Đường EC2 → internal Classic LB → engine hoạt động: proxy không token trả 401; có token guest, `/scores/workloads` và `/scores/infrastructure` trả 200 và trùng dữ liệu với response engine trong evidence smoke.
- Thời gian lần chạy lại (cluster đã có): preflight 27s, network 62s, eks 284s, secrets 360s, argocd_healthy 784s, backstage_ec2 844s, backstage_ready 979s, smoke xong 1395s.

### Lỗi 1: token EKS hết hạn giữa `terraform apply` (đã có bản sửa, PR #18)
- `helm_release.argocd` và `kubernetes_service_account_v1.cluster_autoscaler` báo `Unauthorized`.
- `data.aws_eks_cluster_auth` được đọc ngay đầu apply (03:09 UTC); token có hạn 15 phút. EKS mất 13m21s, node group 1m46s, cộng add-on.
- Xử lý trong buổi: chạy lại `aws-up` (apply đọc token mới), 3 added.
- Sửa gốc: provider `kubernetes` và `helm` dùng `exec` (`aws eks get-token`). `terraform plan` trên cluster đang chạy: No changes.

### Lỗi 2: `aws-up.sh` cảnh báo nhầm "Backstage proxy → engine lỗi" (PR #18)
- Script kiểm `/scores` bằng `curl -f` ở bước 5, trước khi `smoke.sh` (bước 6) chạy scan. Engine trả 404 "No cluster-wide scores available", đúng thiết kế (audit 5.3).
- Sửa: 200, hoặc 404 có nội dung đó, đều tính là tới được engine.
- Hệ quả cần ghi vào SETUP: `smoke.sh` chỉ scan namespace `compliance-test`, nên điểm cluster trên `/compliance` chỉ có sau một scan toàn cluster (nút Run Scan trên UI hoặc `POST /scans {}`).

### Lỗi 3: dashboard trắng trên EC2 do CSP `upgrade-insecure-requests` (PR #17)
- Built-in browser tải HTML 200 nhưng mọi JS/CSS lỗi `net::ERR_SSL_PROTOCOL_ERROR`.
- Backstage (helmet) gửi CSP mặc định có `upgrade-insecure-requests`; EC2 phục vụ HTTP thuần trên Elastic IP, nên trình duyệt đổi request tài nguyên sang `https://<eip>:7007`.
- Trình duyệt miễn cho `localhost`, nên job `backstage-e2e` trong CI không lộ lỗi. Đây là lý do "CI xanh" chưa đủ.
- Sửa: `backend.csp.upgrade-insecure-requests: false` trong `app-config.production.yaml`; `scripts/backstage-e2e.sh` thêm bước 3a2 fail nếu header còn directive này.

## Các file đã thay đổi
- PR #17 (`fix/backstage-csp-http`): `backstage/app-config.production.yaml`, `scripts/backstage-e2e.sh`.
- PR #18 (`fix/eks-exec-token-proxy-check`): `infrastructure/02-cluster-eks/provider.tf`, `scripts/aws-up.sh`.
- Evidence: `docs/evidence/aws/20261207T030351Z-up/` (dry-run), `20261207T030635Z-up/` (lần 1, lỗi), `20261207T032825Z-up/` (lần 2, smoke PASS), `docs/evidence/backstage/20261207T035224Z-eks/`. Account id, Elastic IP và IP public của người dùng đã được che.
- `context/2026-11-15_testable-rebuild-progress.md`: nhật ký lệnh AWS của buổi.

## Ghi chú / Vấn đề còn lại
- `aws-up.sh` ghi account id vào `steps.log`, `meta.txt`, `image-digests.tsv`; buổi này che bằng tay trước khi commit. 29 file commit từ các buổi trước vẫn chứa account id, chờ người dùng quyết định.
- Provider exec cần aws-cli v2 trong PATH của máy chạy terraform. Chưa kiểm bằng một lần `aws-up` từ đầu.
- `instance_type` mặc định `t3.small` chưa được thử; buổi này dùng `t3.medium`.
