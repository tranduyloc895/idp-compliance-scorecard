# Buổi 7 — PR 2: GitHub OAuth trên EC2, cấu hình hai lớp, SSM tunnel (D4/D5) và plugin GitHub Actions

**Ngày:** 2026-12-23
**Thành phần:** backstage | infrastructure | other
**Loại:** feature

## Mô tả
Thực hiện PR 2 (`feat/backstage-github-auth`, sửa vấn đề **#25** từ audit, đề cương 4.1.3) theo `docs/plans/idp-core-completion.md` với quyết định D4 và D5:
- **Hai lớp cấu hình xác thực:**
  - Chuyển `auth.providers.guest.dangerouslyAllowOutsideDevelopment` ra khỏi `backstage/app-config.production.yaml`.
  - Tạo `backstage/app-config.guest.yaml` (CI e2e, local) và `backstage/app-config.ec2.yaml` (EC2: `auth.environment: production`, `auth.providers.github.production` với resolver `usernameMatchingUserEntityName`, KHÔNG bật `dangerouslyAllowSignInWithoutUserInCatalog`, `integrations.github` nhận `GITHUB_SCAFFOLDER_TOKEN`, và `backend.auth.externalAccess` static token `BACKSTAGE_SERVICE_TOKEN` giới hạn plugin `proxy` + `catalog`).
  - `backstage/Dockerfile` copy cả 4 file config và chọn lớp qua `BACKSTAGE_AUTH_CONFIG` (mặc định `app-config.guest.yaml`). `backstage/docker-compose.yml` bind `127.0.0.1:7007:7007`, dùng `env_file` (optional `.env`) và kế thừa biến bí mật không dùng `:-` để tránh truyền chuỗi rỗng `""` (vốn làm backend dừng khi khởi động).
- **Backend & Frontend Auth + GitHub Actions plugin:**
  - `backstage/packages/backend/src/index.ts` nạp `@backstage/plugin-auth-backend-module-github-provider`.
  - `backstage/packages/app/src/App.tsx`: `AdaptiveSignInPage` hiển thị nút GitHub khi có `auth.providers.github` (frontend-visible) và chỉ hiển thị Guest khi lớp cấu hình cho phép (`auth.environment === 'development'` hoặc `dangerouslyAllowOutsideDevelopment: true`).
  - Cài `@backstage-community/plugin-github-actions@1.7.1` (khớp Backstage 1.57.4) và gắn `EntityGithubActionsContent` + `isGithubActionsAvailable` vào tab CI/CD trong `EntityPage.tsx`. Ghi rõ hạn chế vào `backstage/README.md`: plugin chỉ đọc `github.com/project-slug` nên liệt kê workflow run của cả monorepo; link `CI Pipeline` (`ci-<service>.yml`) trong catalog bù cho hạn chế này.
- **SSM Secrets, EC2 Userdata và SSM Tunnel (D5):**
  - `scripts/ssm-put-secrets.sh` và `scripts/secrets.env.example`: bổ sung `backstage/github-client-id`, `backstage/github-client-secret`, `backstage/scaffolder-token` (tuỳ chọn) và `backstage/service-token` (tự sinh).
  - `infrastructure/05-backstage-ec2/`: mặc định `backstage_base_url = "http://localhost:7007"`, `allowed_http_cidrs = []` (không mở port 7007 ra Internet); `userdata.sh.tftpl` đọc tham số SSM bắt buộc (thiếu thì dừng ngay với thông báo lỗi rõ, không quay về guest, không in giá trị secret) và chỉ ghi `GITHUB_SCAFFOLDER_TOKEN` vào `.env` khi khác rỗng.
  - Tạo `scripts/backstage-tunnel.sh` mở SSM port-forwarding `localhost:7007 -> EC2:7007` (đã cài `session-manager-plugin` v1.2.936.0 trong WSL `~/tools/bin`).
  - `scripts/aws-up.sh`: preflight kiểm tồn tại tham số SSM bắt buộc (không đọc giá trị), đóng port 7007 (`allowed_http_cidrs=[]`), và kiểm readiness + guest bị từ chối + proxy → engine bằng static service token qua SSM Run Command thay cho Elastic IP + guest token.
- **CI E2E (`scripts/backstage-e2e.sh`):**
  - Giữ nguyên E2E guest (`app-config.guest.yaml`) + Playwright xanh.
  - Bổ sung bước 5 khởi động lại đúng image vừa build với `BACKSTAGE_AUTH_CONFIG=app-config.ec2.yaml` và giá trị giả: kiểm readiness HTTP 200, `/api/auth/guest/refresh` bị từ chối (!= 200), `/api/auth/github/start?env=production` chuyển hướng 302 tới `https://github.com/login/oauth/authorize`, và proxy từ chối 401 khi không có token / trả 200 với static service token.

## Các file đã thay đổi
- `backstage/app-config.production.yaml`, `app-config.guest.yaml` (mới), `app-config.ec2.yaml` (mới)
- `backstage/Dockerfile`, `backstage/docker-compose.yml`, `backstage/.env.example`, `backstage/README.md`
- `backstage/packages/backend/src/index.ts`
- `backstage/packages/app/package.json`, `backstage/yarn.lock`, `backstage/packages/app/src/App.tsx`, `backstage/packages/app/src/components/catalog/EntityPage.tsx`
- `infrastructure/05-backstage-ec2/{main.tf,variables.tf,outputs.tf,userdata.sh.tftpl}`
- `scripts/ssm-put-secrets.sh`, `scripts/secrets.env.example`, `scripts/backstage-tunnel.sh` (mới), `scripts/aws-up.sh`, `scripts/backstage-e2e.sh`

## Ghi chú / Vấn đề còn lại
- Kiểm tra local PASS: `validate-local.sh placeholders yaml sh tf py` (Terraform fmt/validate/tflint cả 6 module, pytest 199 passed); WSL Backstage (`yarn install --immutable`, `yarn tsc`, app & backend lint, Jest tests, `contract:build`, `build:backend`) PASS; đã test config-loader xác nhận `GITHUB_SCAFFOLDER_TOKEN` unset OK và `""` dừng lỗi đúng kỳ vọng.
- Chưa nạp 4 tham số SSM mới lên AWS (chờ xác nhận của người dùng trước khi chạy `scripts/ssm-put-secrets.sh`).
- Đăng nhập GitHub OAuth thật bằng trình duyệt qua `http://localhost:7007` sẽ kiểm ở Bước 5 (WSL local) và Lab 7 (EC2 qua SSM tunnel).

