# Backstage IDP Portal — Retail Store

Workspace Backstage của khóa luận: Software Catalog cho Retail Store, trang **Compliance Scorecard** (plugin `compliance-scorecard`) và template Golden Path `new-microservice`. Chạy trên một EC2 bằng Docker Compose; dữ liệu tuân thủ lấy từ compliance engine trong EKS qua proxy backend.

Runbook dựng và huỷ nằm ở [`docs/SETUP.md`](../docs/SETUP.md) (mục "Backstage trên EC2"). File này mô tả workspace.

## Trạng thái (2026-12-07)

| Hạng mục | Trạng thái | Kiểm chứng |
|---|---|---|
| Workspace build, `tsc`, image | Đạt | CI `validate` (job `backstage`), `CI — backstage` |
| Dashboard với dữ liệu fixture | Đạt | CI job `backstage-e2e` (Playwright, Chromium) |
| Dashboard trên EC2 với dữ liệu EKS | Đạt (image `0a13468`) | Browser thật, buổi 2026-12-07: `docs/evidence/backstage/20261207T035224Z-eks/` |
| Đăng nhập | Guest, chỉ cho lab | GitHub OAuth (audit #25) chưa làm |
| Template `new-microservice` | Hiện ở Create, chưa chạy thật | Cần GitHub token (audit #27, ngoài phạm vi) |
| Plugin Argo CD, GitHub Actions | Chưa cài | Entity đã có annotation `argocd/app-name` |

## Kiến trúc

```
Browser (IP được phép /32)
   │  http://<elastic-ip>:7007      HTTP thuần, guest auth: chỉ cho lab
   ▼
EC2 (Amazon Linux 2023, Docker Compose, /opt/backstage)
   ├─ backstage  :7007   backend phục vụ cả frontend (một port)
   │     └─ /api/proxy/compliance-engine/<path>  →  ${COMPLIANCE_ENGINE_URL}/api/v1/<path>
   └─ db         postgres:16-alpine (chỉ localhost)
                     │
                     ▼
        Internal Classic LB  compliance-engine-internal:8000  (trong VPC)
                     ▼
        compliance-engine (EKS, namespace compliance)
```

- Proxy backend yêu cầu token người dùng: gọi không có token trả 401. Plugin gọi qua `fetchApi`.
- `COMPLIANCE_ENGINE_URL` trên EC2 lấy từ SSM `/idp/backstage/compliance-engine-url`, do `scripts/aws-up.sh` ghi.
- Image build ở CI và push lên ECR `retail-store/backstage`. EC2 chỉ pull.

## Version

| Thành phần | Version |
|---|---|
| Backstage | 1.57.4 (`backstage.json`), scaffold `create-app --legacy` |
| Node | `^24.15.0 \|\| ^26.13.0` (image `node:24-trixie-slim`) |
| Yarn | 4.13.0 (corepack), `nodeLinker: node-modules` |
| React | 18 |
| PostgreSQL | 16 (production); SQLite trong bộ nhớ khi `yarn start` |

## Cấu trúc

```
backstage/
├── app-config.yaml              Cấu hình gốc (dev): SQLite, guest, proxy, catalog
├── app-config.production.yaml   Ghi đè cho image: PostgreSQL, BACKSTAGE_BASE_URL, CSP cho HTTP
├── Dockerfile                   Multi-stage; entry `node packages/backend`
├── docker-compose.yml           backstage + db; userdata của EC2 dùng nguyên file này
├── .env.example                 Biến cho compose (.env bị git ignore)
├── catalog/                     System `retail-store`, 5 Component, Group `platform-team`
├── templates/new-microservice/  Golden Path template + skeleton
├── packages/app/                Frontend: route /compliance, card trên EntityPage, e2e Playwright
├── packages/backend/            Backend (new backend system)
├── plugins/compliance-scorecard/  Plugin dashboard (React) + client API
└── scripts/deploy.sh            Đổi image trên EC2 đang chạy (SSM Run Command)
```

## Phát triển

Máy local không chạy Docker hay cluster. `yarn install` chạy trên filesystem Linux của WSL (`/mnt/c` quá chậm):

```bash
export PATH="$HOME/tools/node24/bin:$PATH"
```

```bash
rsync -a --exclude node_modules --exclude dist /mnt/c/workspace/it/project/idp-compliance-scorecard/backstage/ ~/work/idp-backstage/
```

```bash
cd ~/work/idp-backstage && yarn install --immutable && yarn tsc
```

Nếu `yarn install` đổi `yarn.lock`, chép file đó về repo **trước** lần rsync kế tiếp, nếu không lockfile bị ghi đè.

Các lệnh khác: `yarn build:backend`, `yarn contract:build` (kiểm contract với engine, audit 5.1), `yarn test:e2e`.

## Kiểm thử

- **`validate` → job `backstage`:** `yarn install --immutable`, `tsc`, `build:backend`, `contract:build`.
- **`validate` → job `backstage-e2e`** (`scripts/backstage-e2e.sh`): dựng engine bằng fixture, chạy image Backstage vừa build, kiểm API qua proxy, rồi chạy `packages/app/e2e-tests/app.test.ts`.
  - Test gỡ `crypto.randomUUID` và `crypto.subtle` trước khi app tải để giả lập origin HTTP trên IP.
  - Script fail nếu header CSP còn `upgrade-insecure-requests`.
- **`CI — backstage`** (push `main`, path `backstage/**`): build, Trivy gate (CRITICAL có bản sửa thì chặn), push ECR với tag là SHA ngắn.
- **CI xanh chưa đủ.** `localhost` là secure context nên e2e không thay được việc mở dashboard trên EC2 bằng browser thật. Ba lỗi của buổi 2026-12-07 chỉ lộ ra trên EC2.

Chạy e2e với một Backstage đang chạy (cần Playwright và Chromium):

```bash
PLAYWRIGHT_URL=http://<host>:7007 E2E_EVIDENCE_DIR=<dir> yarn test:e2e
```

## Triển khai trên EC2

Dựng cùng lớp tạo-huỷ:

```bash
bash scripts/aws-up.sh --yes --with-backstage
```

Đổi image mà không tạo lại EC2 (sau khi `CI — backstage` push tag mới):

```bash
AWS_PROFILE=idp bash backstage/scripts/deploy.sh <tag>
```

`deploy.sh` gửi lệnh qua SSM Run Command: login ECR, sửa `BACKSTAGE_IMAGE` trong `/opt/backstage/.env`, `docker compose pull` và `up -d`. Không có SSH key; cần EC2 đăng ký với SSM (AMI chuẩn của AL2023, không phải bản minimal).

## Dashboard

- **`/compliance`:** điểm cluster và 4 miền, điểm hạ tầng (kube-bench), điểm từng workload trong `compliance.workloadNamespace` (mặc định `compliance-test`), xu hướng điểm, bảng findings.
  - Bấm một workload để lọc findings; bấm lại để bỏ lọc. Bảng chỉ hiện finding của scan đang hiển thị điểm.
  - Chọn một finding FAIL rồi **Load Rule-based Recommendation** để xem rule, cách sửa và YAML.
  - **Scan Now** gọi `POST /scans` toàn cluster. Điểm cluster cần ít nhất một scan toàn cluster; engine cũng tự scan 30 phút một lần.
  - Scan thiếu nguồn dữ liệu không sinh ra điểm cao (audit 5.2): thẻ workload hiện "no data" và "—"; thẻ cluster hiện điểm kèm "coverage N%". Biểu đồ Domain Breakdown vẽ miền lỗi là 0, và biểu đồ xu hướng vẫn vẽ scan không hợp lệ.
  - AI Summary báo 503 khi engine không có `GEMINI_API_KEY`.
- **Trang entity của Component:** card Compliance Score. Card hiện điểm **toàn cluster**, chưa phải điểm riêng của component đó.

## Hạn chế đã biết

- **Plugin `@backstage-community/plugin-github-actions` (1.7.1):** chỉ đọc annotation `github.com/project-slug` và liệt kê workflow run của **cả monorepo**, không lọc theo từng file workflow. Các entity trong `catalog/*.yaml` bổ sung link `CI Pipeline` trỏ thẳng tới `ci-<service>.yml` để bù hạn chế này. (Không nâng lên 1.8.0 vì yêu cầu Backstage mới hơn 1.57.4.)
- **Guest auth chỉ dùng cho CI và local (`app-config.guest.yaml`).** Trên EC2 (`app-config.ec2.yaml`, quyết định D4/D5), guest bị tắt, đăng nhập bắt buộc bằng GitHub OAuth (resolver `usernameMatchingUserEntityName`), và truy cập qua SSM tunnel (`scripts/backstage-tunnel.sh`, `http://localhost:7007`) thay vì mở port 7007 ra Internet.
- Vì chạy HTTP (tunnel/localhost), image tắt directive CSP `upgrade-insecure-requests` và cài polyfill cho `crypto.randomUUID` (`packages/app/src/insecureContextPolyfill.ts`). Sau khi triển khai HTTPS có thể bỏ cả hai.
- Recommendation cho finding CVE của Trivy (rule SC-002) đính kèm YAML mẫu không khớp. Lỗi ở `compliance-engine/app/recommender`.
- Template `new-microservice` chưa hoàn tất phần scaffold monorepo (PR 4, audit #27).

## Troubleshooting

Các lỗi đã gặp thật, kèm nguyên nhân và cách xử lý, ghi trong bảng Troubleshooting của [`docs/SETUP.md`](../docs/SETUP.md).

Xem log trên EC2 (qua SSM Session Manager):

```bash
cd /opt/backstage && docker compose logs --tail 100 backstage
```

Log userdata: `/var/log/userdata.log`, hoặc từ máy ngoài: `aws ec2 get-console-output --instance-id <id> --latest`.
