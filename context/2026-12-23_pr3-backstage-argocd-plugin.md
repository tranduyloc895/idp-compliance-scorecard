# Buổi 7 — PR 3: Tích hợp plugin Argo CD (frontend 3.3.0 / backend 1.9.0), RBAC chỉ đọc, internal LB GitOps và sinh token trong aws-up

**Ngày:** 2026-12-23
**Thành phần:** backstage | infrastructure | gitops | other
**Loại:** feature

## Mô tả
Thực hiện PR 3 (`feat/backstage-argocd-plugin`, đề cương 4.1.3) theo `docs/plans/idp-core-completion.md`:
- **Plugin Backstage Argo CD:**
  - Cài `@backstage-community/plugin-argocd@3.3.0` (import từ `/legacy`) vào `backstage/packages/app/package.json` và `@backstage-community/plugin-argocd-backend@1.9.0` vào `backstage/packages/backend/package.json` (khớp dependency trong `yarn.lock`).
  - Nạp `@backstage-community/plugin-argocd-backend` trong `backstage/packages/backend/src/index.ts`.
  - Gắn `ArgocdDeploymentSummary` vào Overview và `ArgocdDeploymentLifecycle` vào tab CI/CD (song song với `EntityGithubActionsContent`) trong `EntityPage.tsx`, bọc bằng `isArgocdConfigured`.
  - Đặt `argocd.appLocatorMethods: []` trong `backstage/app-config.yaml` để backend khởi động bình thường khi chưa cấu hình Argo CD và frontend không báo thiếu config trên EntityPage; tạo lớp `backstage/app-config.argocd.yaml` chỉ nạp trong `Dockerfile` khi `ARGOCD_URL` khác rỗng.
- **Argo CD RBAC & Internal LB trong GitOps:**
  - `infrastructure/02-cluster-eks/argocd.tf`: thêm account `backstage` (`accounts.backstage = "apiKey"`, không có `login`) và RBAC chỉ cấp `p, role:backstage-readonly, applications, get, */*, allow`.
  - Tạo `idp-gitops/platform/argocd/service-internal-lb.yaml` (`argocd-server-internal`, internal Classic LB trong VPC, port `80 -> 8080`, selector khớp `argocd-server`) và `idp-gitops/argocd/platform-argocd-internal-lb-application.yml`.
  - Cập nhật ghi chú "LoadBalancer DUY NHẤT" ở `idp-gitops/compliance/compliance-engine/service-internal-lb.yaml` và bảng chi phí trong `docs/SETUP.md` (2 internal Classic LB: `compliance-engine-internal` + `argocd-server-internal`, `~$0.050/h`).
  - `scripts/k8s-render-check.sh`: validate `platform/argocd` với `kubeconform -strict` và đối chiếu tự động `spec.selector` của `argocd-server-internal` với chart upstream `argo/argo-cd`.
- **Sinh token & truyền SSM cho EC2:**
  - `scripts/aws-up.sh`: sau khi Argo CD Healthy và trước khi apply `05-backstage-ec2`, chờ hostname của `argocd-server-internal`, ghi SSM `backstage/argocd-url`, tạo port-forward ngắn hạn gọi Argo CD REST API (`POST /api/v1/session` → `POST /api/v1/account/backstage/token`, hạn 24h) để sinh token cho account `backstage` và ghi SSM SecureString `backstage/argocd-token` (không in mật khẩu/token ra log).
  - `infrastructure/05-backstage-ec2/userdata.sh.tftpl` đọc `backstage/argocd-url` và `backstage/argocd-token` bằng `require_ssm` và ghi vào `/opt/backstage/.env`.
- **CI E2E (`scripts/fake-argocd-server.py`, `scripts/backstage-e2e.sh`, `app.test.ts`):**
  - Bước 2–4 chạy Backstage **không có `ARGOCD_URL`** (chứng minh backend khởi động được khi không cấu hình Argo CD).
  - Bước 4b chạy `scripts/fake-argocd-server.py` (yêu cầu Bearer token, trả fixture `Synced`/`Healthy` cho 5 service), kiểm API `/api/backstage-community-argocd/find/name/retail-store-ui?expand=applications` trả 200 và chạy Playwright kiểm `ArgocdDeploymentSummary` (Overview) + `ArgocdDeploymentLifecycle` (tab CI/CD) hiển thị `retail-store-ui`, `Synced`, `Healthy`.
  - Bước 5 tiếp tục kiểm lớp EC2 (`app-config.ec2.yaml`) không có `ARGOCD_URL`.

## Các file đã thay đổi
- `backstage/packages/app/package.json`, `backstage/packages/backend/package.json`, `backstage/yarn.lock`
- `backstage/app-config.yaml`, `backstage/app-config.argocd.yaml` (mới), `backstage/app-config.ec2.yaml`, `backstage/Dockerfile`, `backstage/docker-compose.yml`, `backstage/.env.example`
- `backstage/packages/backend/src/index.ts`, `backstage/packages/app/src/components/catalog/EntityPage.tsx`, `backstage/packages/app/e2e-tests/app.test.ts`
- `infrastructure/02-cluster-eks/argocd.tf`, `infrastructure/05-backstage-ec2/userdata.sh.tftpl`
- `idp-gitops/platform/argocd/service-internal-lb.yaml` (mới), `idp-gitops/argocd/platform-argocd-internal-lb-application.yml` (mới), `idp-gitops/compliance/compliance-engine/service-internal-lb.yaml`
- `docs/SETUP.md`
- `scripts/aws-up.sh`, `scripts/k8s-render-check.sh`, `scripts/fake-argocd-server.py` (mới), `scripts/backstage-e2e.sh`

## Ghi chú / Vấn đề còn lại
- Đã nạp 4 tham số SSM của PR 2 (`github-client-id`, `github-client-secret`, `scaffolder-token`, `service-token`) thành công trước khi làm PR 3 (tổng 11 tham số dưới `/idp`).
- Hai tham số `backstage/argocd-url` và `backstage/argocd-token` sẽ do `scripts/aws-up.sh` tạo tự động khi dựng cụm ở Lab 7 (Bước 6).
- Cần theo dõi Trivy scan image Backstage trong CI `backstage-e2e` sau khi thêm 2 gói plugin Argo CD.

