# Buổi 7 — Lab 7 trên EKS + Cập nhật tài liệu Bước 7 (Hoàn tất IDP Core)

**Ngày:** 2026-12-24
**Thành phần:** infrastructure, backstage, gitops, microservices, docs
**Loại:** experiment

## Mô tả

Hoàn tất Bước 6 (Lab 7 trên EKS + EC2) và Bước 7 (tài liệu) của kế hoạch `docs/plans/idp-core-completion.md`, đóng toàn bộ phạm vi đề cương 2.2 (IDP Core), 4.1.3, 3.3.3, 3.3.4 và hai mục audit #25, #27:

1. **Dựng Lab 7 (`aws-up.sh --with-backstage --yes`, `04:15:31Z → 04:57:46Z`, 2535s ≈ 42,2 phút gồm `smoke.sh`):**
   - 24/24 Argo CD apps `Synced/Healthy` (gồm `platform-argocd-internal-lb` và `golden-demo`); Backstage EC2 `t3.medium` đóng port 7007 (`allowed_http_cidrs=[]`), guest auth trả HTTP **403** (D4), truy cập qua SSM tunnel `http://localhost:7007` (D5).
   - Hồi quy `smoke.sh` PASS khớp 100% Lab 6: A **31.15** (`nginx@sha256:d7651a0bea49...`), B **100.0** (`af35719-4`), C **40.64**, infra **28.75**; 5/5 Retail Store services giữ nguyên **16.41** (`valid=true`, `cov=1.0`); `golden-path/demo` đạt **100.0 Excellent**.
   - Xác minh qua SSM tunnel EC2: Catalog tự phát hiện `demo` & `live`, plugin Argo CD trả `Synced/Healthy` cho cả 7 ứng dụng, proxy trả đầy đủ scores + Gemini AI Summary (`latency_ms=2857.52`) + AI Recommendation (`latency_ms=1145.21`).
2. **Triển khai sống service Golden Path thứ hai `live` (PR #31, merge `06:21:50Z`):**
   - CI `validate` PASS 17/17 (`51516114013`); `CI — Golden Path` (`51525864889`) hoàn tất sau `+2m19s` (tạo ECR `golden/live`, 0 CVE CRITICAL/HIGH, ghi tag `3420f89`).
   - Argo CD `golden-live` `Synced/Healthy` sau `+5m28s`, Pod Ready sau `+5m31s`, đủ Kyverno + Trivy reports sau `+5m49s`, chấm điểm sau `+6m17s`: **100.0 Excellent** (`valid=true`, `coverage=1.0`, `12/12 pass`), hiện trên Backstage EC2 sau `+6m18s`.
3. **Vòng khắc phục 3.3.3 trên `live`:**
   - Commit `c04e7ce` (`readOnlyRootFilesystem: false`) → điểm giảm `100.00 → 86.54 Good` (`WS=75`, finding `#31627`, rule `WS-003` `0.294ms` + Gemini `1177.44ms` `$0.0014218`).
   - Commit `33518a3` (`readOnlyRootFilesystem: true`) → điểm phục hồi `86.54 → 100.00 Excellent` (`scan 12`, xác nhận cả Engine lẫn EC2 Proxy).
4. **Đo 3.3.4 bằng Prometheus (cửa sổ 90 phút, cluster uptime ~115 phút):**
   - 2× `t3.large`: CPU TB `14.64%` / `21.04%` (`kubectl top`: 11% / 26%), RAM TB `27.13%` / `49.93%` (`kubectl top`: 35% / 65%), **37/37 pod thường trực đạt 100.0% Ready**, 0 restart ở 6/7 namespace.
5. **Huỷ tài nguyên AWS sạch (`06:35Z → 07:04:32Z`):**
   - `aws-down.sh` bị ngắt giữa chừng khi server restart sau khi huỷ xong EC2 & K8s apps; đã mở khoá state cũ và hoàn tất `terraform destroy` `02-cluster-eks` (26) + `01-network` (19).
   - Kiểm tra độc lập lúc `07:04:32Z` (`docs/evidence/aws/20261224T063535Z-down/independent-check.txt`): **0** EKS, EC2, NAT, EIP, ELB, VPC lab, EBS, ENI, IAM role lab. Lớp nền còn nguyên (10 ECR, 13 SSM, S3 state, OIDC). Thời gian chạy ≈ 168 phút (ước tính ≈ \$1.18).
6. **Bước 7 — Cập nhật tài liệu:** `docs/SETUP.md`, `backstage/README.md`, `backstage/scripts/setup-oauth.md`, `context/2026-11-15_testable-rebuild-progress.md`, `CLAUDE.md`, và `graphify update .`.

## Các file đã thay đổi

- `docs/evidence/aws/20261224T041531Z-up/**` — bằng chứng dựng Lab 7 + `smoke.sh` (đã che account ID)
- `docs/evidence/aws/20261224T041531Z-lab7/**` — bằng chứng Lab 7 (hồi quy, EC2 tunnel/proxy/Argo CD/AI, mốc giờ `live`, vòng 3.3.3, Prometheus 3.3.4, `README.md`)
- `docs/evidence/aws/20261224T063535Z-down/**` — bằng chứng huỷ Lab 7 + `independent-check.txt`
- `docs/SETUP.md` — cập nhật mục Backstage EC2 (D4/D5, SSM tunnel, 2 internal LB, Golden Path) và bảng chi phí Lab 7
- `backstage/README.md` — cập nhật trạng thái 2026-12-24, kiến trúc SSM tunnel + 2 internal LB, danh sách config layers
- `backstage/scripts/setup-oauth.md` — viết lại theo kiến trúc SSM tunnel (`http://localhost:7007` cố định, không phụ thuộc Elastic IP) và Fine-grained PAT monorepo
- `context/2026-11-15_testable-rebuild-progress.md` — bổ sung bảng PR #26–#31, nhật ký AWS Lab 7, và đóng trạng thái audit #25, #27
- `CLAUDE.md` — cập nhật trạng thái sau Buổi 7 (git ignored, cập nhật trên đĩa local)

## Ghi chú / Vấn đề còn lại

- Ảnh chụp trình duyệt GitHub OAuth, tab CI/CD và Scaffolder `/create` được lưu từ Bước 5 (`docs/evidence/backstage/20261224T0247Z-golden-path-local/`); trên EC2 Lab 7 do Chrome DevTools MCP chưa kết nối và người dùng không chụp thủ công nên xác minh trực tiếp qua SSM tunnel API.
- Hai service minh chứng `demo` (PR #30) và `live` (PR #31) được giữ lại trong GitOps và ECR (`golden/demo`, `golden/live`, ~vài MB, không tính phí giờ); nếu muốn gỡ sau này cần xoá khỏi GitOps trước rồi mới xoá ECR repo.
- Lỗi ngoài phạm vi Buổi 7: AI Executive Summary bỏ sót finding Critical (`compliance-engine/app/recommender/ai_recommender.py`) tách thành PR riêng nếu cần xử lý sau.
