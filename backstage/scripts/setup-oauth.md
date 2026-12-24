# GitHub OAuth App & Fine-grained PAT Setup Guide

Backstage sử dụng **GitHub OAuth** để xác thực người dùng trên EC2 (quyết định D4: tắt guest trên EC2, chỉ cho phép `User` đã đăng ký trong `backstage/catalog/org.yaml`) và **Fine-grained PAT** cho Scaffolder Golden Path cùng tự động phát hiện Catalog (`idp-microservices/golden/*/catalog-info.yaml`).

Theo **quyết định D5**, port `7007` trên EC2 **không mở ra Internet** (`allowed_http_cidrs=[]`); người dùng truy cập Backstage EC2 qua **AWS SSM port-forwarding tunnel** tại `http://localhost:7007`. Nhờ đó Callback URL **luôn cố định ở `http://localhost:7007`** cho cả local dev (`yarn start`) lẫn EC2 qua các buổi lab — **không phụ thuộc Elastic IP** (Elastic IP bị huỷ sau mỗi lần `aws-down.sh` và cấp mới khi `aws-up.sh`, không giữ nguyên giữa các buổi lab).

## Prerequisites

- Tài khoản GitHub đã khai báo trong `backstage/catalog/org.yaml` (hiện tại: `User/tranduyloc895` thuộc `Group/platform-team`).
- AWS CLI v2 (`AWS_PROFILE=idp`) và `session-manager-plugin` đã cài trong WSL (`~/tools/bin`).

## Bước 1: Tạo GitHub OAuth App

1. Truy cập: **https://github.com/settings/developers** → **OAuth Apps** → **New OAuth App**.
2. Điền thông tin:

   | Field | Value |
   |---|---|
   | **Application name** | `IDP Portal Retail Store` |
   | **Homepage URL** | `http://localhost:7007` |
   | **Authorization callback URL (Redirect URI)** | `http://localhost:7007/api/auth/github/handler/frame` |
   | **Enable Device Flow** | Để trống (không cần) |

3. Bấm **Register application**, copy **Client ID**, sau đó bấm **Generate a new client secret** và copy **Client Secret** (chỉ hiện 1 lần).

## Bước 2: Tạo Fine-grained Personal Access Token (PAT) cho Scaffolder

Golden Path mở PR vào chính monorepo và dùng chung `.github/workflows/ci-golden-path.yml`, nên **không cấp quyền Workflows** (nguyên tắc tối thiểu quyền):

1. Truy cập: **https://github.com/settings/personal-access-tokens/new** (Fine-grained PAT).
2. Cấu hình:
   - **Expiration:** chọn hạn ngắn (vd 7–30 ngày).
   - **Repository access:** **Only select repositories** → chọn duy nhất `tranduyloc895/idp-compliance-scorecard`.
   - **Repository permissions:**
     - **Contents:** Read and write
     - **Pull requests:** Read and write
     - **Metadata:** Read-only (tự bật)
     - **Workflows:** No access (KHÔNG cấp)
3. Bấm **Generate token** và copy giá trị token.

## Bước 3: Lưu vào `scripts/secrets.env` và nạp lên AWS SSM

**Không SSH vào EC2 và không sửa tay `/opt/backstage/.env`.** Mọi secret đi từ `scripts/secrets.env` (đã git ignore) vào AWS SSM Parameter Store (SecureString), và `userdata.sh.tftpl` tự đọc khi dựng EC2:

1. Mở `scripts/secrets.env` (sao chép từ `scripts/secrets.env.example` nếu chưa có) và điền 3 biến (không commit file này):
   ```env
   GITHUB_OAUTH_CLIENT_ID=<client-id>
   GITHUB_OAUTH_CLIENT_SECRET=<client-secret>
   GITHUB_SCAFFOLDER_TOKEN=<fine-grained-pat>
   ```
2. Nạp lên SSM (chạy trong WSL với `AWS_PROFILE=idp`; tự sinh thêm `/idp/backstage/service-token` cho healthcheck `aws-up.sh`):
   ```bash
   AWS_PROFILE=idp bash scripts/ssm-put-secrets.sh --dry-run
   AWS_PROFILE=idp bash scripts/ssm-put-secrets.sh
   ```
   *(Dùng thêm `--overwrite` nếu cần cập nhật giá trị đã tồn tại.)*

## Bước 4: Truy cập và xác minh

### Trên EC2 (sau khi `aws-up.sh --yes --with-backstage` xong)

Mở SSM tunnel từ WSL:

```bash
AWS_PROFILE=idp bash scripts/backstage-tunnel.sh
```

Mở trình duyệt tới **`http://localhost:7007`**:
- Trang đăng nhập **chỉ hiển thị GitHub** (guest đã tắt trên EC2; `/api/auth/guest/refresh` trả HTTP 403).
- Đăng nhập GitHub → `/settings` hiển thị đúng `User Entity: Tran Duy Loc` và `Ownership Entities: Tran Duy Loc, Platform Team`.

### Local dev ở WSL (`yarn start`)

Sao chép `backstage/app-config.local.example.yaml` thành `backstage/app-config.local.yaml` (git ignore), nạp biến từ `scripts/secrets.env` và chạy `yarn start`:
- Frontend chạy ở `http://localhost:3000`, backend ở `http://localhost:7007` → dùng chung đúng Callback URL `http://localhost:7007/api/auth/github/handler/frame` mà không cần sửa OAuth App.

## Callback URL Reference

| Environment | Browser URL | Callback URL (backend `:7007`) |
|---|---|---|
| EC2 via SSM tunnel (`app-config.ec2.yaml`) | `http://localhost:7007` | `http://localhost:7007/api/auth/github/handler/frame` |
| Local dev (`yarn start` + `app-config.local.yaml`) | `http://localhost:3000` | `http://localhost:7007/api/auth/github/handler/frame` |
