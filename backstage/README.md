# Backstage IDP Portal — Retail Store

Workspace Backstage của khóa luận: Software Catalog cho 5 Retail Store services + các service Golden Path, trang **Compliance Scorecard** (plugin `compliance-scorecard`), tích hợp **GitHub OAuth**, **Argo CD**, **GitHub Actions**, và Golden Path Template `new-microservice` (Go 1.26 distroless nonroot). Chạy trên một EC2 bằng Docker Compose, đóng port 7007 ra Internet và truy cập qua **AWS SSM port-forwarding tunnel** (`http://localhost:7007`).

Runbook dựng và huỷ nằm ở [`docs/SETUP.md`](../docs/SETUP.md) (mục "Backstage trên EC2"). Hướng dẫn OAuth & PAT nằm ở [`scripts/setup-oauth.md`](scripts/setup-oauth.md).

## Trạng thái (2026-12-24)

| Hạng mục | Trạng thái | Kiểm chứng |
|---|---|---|
| Workspace build, `tsc`, image | **Đạt** | CI `validate` (job `backstage`), `CI — backstage` (Trivy gate, push ECR) |
| Dashboard với dữ liệu fixture + EC2 auth layer + Argo CD fixture + Scaffolder dry-run | **Đạt** | CI job `backstage-e2e` (`scripts/backstage-e2e.sh`, Playwright + Chromium) |
| GitHub OAuth (#25) + User/Group catalog | **Đạt** | Browser thật Bước 5 (`docs/evidence/backstage/20261224T0247Z-golden-path-local/01-github-oauth-settings.jpg`, User `Tran Duy Loc` / `Platform Team`); EC2 Lab 7 xác nhận guest bị từ chối HTTP 403 (`docs/evidence/aws/20261224T041531Z-lab7/ec2-tunnel-checks.json`) |
| 5 service Retail Store + `EntityComplianceCard` riêng theo workload | **Đạt** | Link/slug monorepo; unit tests (`EntityComplianceCard.test.tsx`); E2E; Lab 7 EKS xác nhận 5/5 service (`ui`, `cart`, `catalog`, `checkout`, `orders`) đạt **16.41** qua EC2 proxy |
| Plugin Argo CD (`3.3.0`/`1.9.0`) & GitHub Actions (`1.7.1`) | **Đạt** | GitHub Actions hiển thị workflow runs thật (`02-ui-cicd-github-actions.jpg`); Lab 7 EC2 plugin Argo CD trả **Synced/Healthy** cho cả 5 Retail Store apps + `golden-demo` + `golden-live` |
| Golden Path Template `new-microservice` (#27, Go distroless) | **Đạt** | Bước 5 tạo `demo` từ `/create` (PR #30, `03-scaffolder-demo-pr30.jpg`, auto ECR `golden/demo`, 0 CVE CRITICAL/HIGH, tự xuất hiện trong Catalog); Lab 7 triển khai `demo` (**100.0**) và `live` (**100.0**, PR #31, vòng 3.3.3 `100.0 → 86.54 → 100.0`) trên EKS thật |

## Kiến trúc

```
Browser (máy dev)
   │  http://localhost:7007         SSM Port-Forwarding Tunnel (scripts/backstage-tunnel.sh, D5)
   │                                Port 7007 đóng trên Security Group (allowed_http_cidrs=[])
   ▼
EC2 (Amazon Linux 2023, t3.medium, Docker Compose, /opt/backstage)
   ├─ backstage  127.0.0.1:7007     app-config.ec2.yaml (GitHub OAuth, tắt guest — D4) + app-config.argocd.yaml
   │     ├─ /api/proxy/compliance-engine/<path>  →  ${COMPLIANCE_ENGINE_URL}/api/v1/<path>
   │     ├─ /api/backstage-community-argocd/*    →  ${ARGOCD_URL} (account backstage, read-only applications/get)
   │     └─ Scaffolder & Catalog wildcard URL    →  GitHub API (Fine-grained PAT, monorepo only)
   └─ db         postgres:16-alpine (chỉ localhost)
                     │
                     ▼ (trong VPC)
        ├─ Internal Classic LB  compliance-engine-internal:8000  →  compliance-engine (EKS, ns compliance)
        └─ Internal Classic LB  argocd-server-internal:80        →  argocd-server (EKS, ns argocd)
```

- Proxy backend yêu cầu token người dùng (hoặc static token `backend.auth.externalAccess` chỉ dùng cho healthcheck của `aws-up.sh`): gọi không có token trả 401.
- Toàn bộ URL và secret trên EC2 lấy từ AWS SSM Parameter Store (`/idp/backstage/*`).
- Image build ở CI (`CI — backstage`) và push lên ECR `retail-store/backstage`. EC2 chỉ pull.

## Version

| Thành phần | Version |
|---|---|
| Backstage | 1.57.4 (`backstage.json`), scaffold `create-app --legacy` |
| Node | `^24.15.0 \|\| ^26.13.0` (image `node:24-trixie-slim`) |
| Yarn | 4.13.0 (corepack), `nodeLinker: node-modules` |
| React | 18 |
| `@backstage-community/plugin-github-actions` | `1.7.1` (khớp Backstage 1.57.4) |
| `@backstage-community/plugin-argocd` / `-backend` | `3.3.0` (`/legacy`) / `1.9.0` |
| PostgreSQL | 16 (production); SQLite trong bộ nhớ khi `yarn start` |

## Cấu trúc

```
backstage/
├── app-config.yaml                Cấu hình gốc (dev): SQLite, proxy, catalog, argocd rỗng mặc định
├── app-config.production.yaml     Ghi đè cho image Docker: PostgreSQL, BACKSTAGE_BASE_URL, CSP HTTP
├── app-config.guest.yaml          Lớp guest (CI e2e & local dev; không dùng trên EC2)
├── app-config.ec2.yaml            Lớp EC2 production: GitHub OAuth, tắt guest, PAT, static token, wildcard catalog
├── app-config.argocd.yaml         Lớp Argo CD (chỉ nạp khi ARGOCD_URL khác rỗng)
├── app-config.local.example.yaml  Mẫu app-config.local.yaml cho phát triển local (OAuth + PAT + wildcard catalog)
├── Dockerfile                     Multi-stage; entry chọn lớp qua BACKSTAGE_AUTH_CONFIG + ARGOCD_URL
├── docker-compose.yml             backstage (bind 127.0.0.1:7007) + db; userdata EC2 dùng nguyên file này
├── catalog/                       System `retail-store`, 5 Component, Group `platform-team`, User `tranduyloc895`
├── templates/new-microservice/    Golden Path template Go 1.26 distroless nonroot + cây monorepo (`./pr-payload`)
├── packages/app/                  Frontend: AdaptiveSignInPage, /compliance, EntityPage (Compliance + Argo CD + GH Actions), e2e
├── packages/backend/              Backend (new backend system): github-provider, argocd-backend, scaffolder-github
├── plugins/compliance-scorecard/  Plugin dashboard + EntityComplianceCard (workload-scoped) + client API
└── scripts/                       deploy.sh (SSM Run Command), setup-oauth.md
```

## Phát triển

Máy local Windows không chạy Docker hay cluster. `yarn install` và `yarn start` chạy trên filesystem Linux của WSL (`/mnt/c` quá chậm):

```bash
export PATH="$HOME/tools/node24/bin:$PATH"
rsync -a --exclude node_modules --exclude dist /mnt/c/workspace/it/project/idp-compliance-scorecard/backstage/ ~/work/idp-backstage/
cd ~/work/idp-backstage && yarn install --immutable && yarn tsc
```

Chạy thử local với GitHub OAuth thật (frontend `:3000`, backend `:7007` — trùng callback OAuth với EC2):

```bash
cp app-config.local.example.yaml app-config.local.yaml   # git ignored
set -a; source /mnt/c/workspace/it/project/idp-compliance-scorecard/scripts/secrets.env; set +a
COMPLIANCE_ENGINE_URL=http://127.0.0.1:8000 NODE_OPTIONS="--no-node-snapshot" yarn start
```

Nếu `yarn install` đổi `yarn.lock`, chép file đó về repo **trước** lần rsync kế tiếp để không ghi đè lockfile.

## Kiểm thử

- **`validate` → job `backstage`:** `yarn install --immutable`, `tsc`, `build:backend`, `contract:build`.
- **`validate` → job `backstage-e2e`** (`scripts/backstage-e2e.sh`):
  1. Dựng engine bằng fixture + image Backstage ở chế độ guest (`app-config.guest.yaml`), kiểm API proxy, điểm A/B/C, catalog 5 component + user + template.
  2. Gọi `POST /api/scaffolder/v2/dry-run` kiểm danh sách 8 file sinh ra chỉ nằm trong 3 đường dẫn monorepo, build Docker image Go 1.26 distroless (`go test`), chạy container `--read-only --cap-drop=ALL --user 65532:65532` kiểm `/health` + `/metrics`, và quét Trivy gate `CRITICAL,HIGH`.
  3. Chạy Playwright (`packages/app/e2e-tests/app.test.ts`), gồm kiểm tra card riêng theo workload, `crypto.randomUUID` polyfill, CSP.
  4. Chạy `scripts/fake-argocd-server.py` + `app-config.argocd.yaml` kiểm plugin Argo CD hiện `Synced/Healthy`.
  5. Khởi động lại với lớp `app-config.ec2.yaml`: kiểm readiness 200, `/api/auth/guest/refresh` bị từ chối, `/api/auth/github/start?env=production` chuyển hướng 302 tới GitHub, static service token trả 200.
- **`CI — backstage`** (push `main`, path `backstage/**`): build, Trivy gate (CRITICAL có bản sửa thì chặn), push ECR với tag là SHA ngắn.

## Triển khai trên EC2

```bash
bash scripts/aws-up.sh --yes --with-backstage
AWS_PROFILE=idp bash scripts/backstage-tunnel.sh   # mở http://localhost:7007
```

Đổi image mà không tạo lại EC2 (sau khi `CI — backstage` push tag mới):

```bash
AWS_PROFILE=idp bash backstage/scripts/deploy.sh <tag>
```

## Dashboard & Entity Pages

- **`/compliance`:** điểm cluster và 4 miền, điểm hạ tầng (kube-bench), điểm từng workload, xu hướng điểm (đánh dấu scan không hợp lệ), bảng findings lọc theo `scan_id`, khuyến nghị Rule-based và AI (Gemini) kèm YAML diff so với cấu hình đang chạy, tab so sánh ba phương án, cùng AI Executive Summary.
- **Trang entity của Component:**
  - **Overview:** `EntityComplianceCard` đọc annotation `idp.compliance/workload: <namespace>/<deployment>` để hiển thị điểm riêng của đúng workload (không có điểm thì hiện "chưa có dữ liệu", **không** thay bằng điểm cluster); `ArgocdDeploymentSummary` hiện trạng thái Sync/Health trực tiếp từ Argo CD.
  - **Tab CI/CD:** `ArgocdDeploymentLifecycle` + `EntityGithubActionsContent`.

## Hạn chế đã biết

- **Plugin `@backstage-community/plugin-github-actions` (1.7.1):** chỉ đọc annotation `github.com/project-slug` và liệt kê workflow run của **cả monorepo**, không lọc theo từng file workflow. Các entity trong `catalog/*.yaml` và Golden Path `catalog-info.yaml` bổ sung link `CI Pipeline` trỏ thẳng tới workflow tương ứng (`ci-<service>.yml` / `ci-golden-path.yml`) để bù hạn chế này. (Không nâng lên 1.8.0 vì yêu cầu Backstage mới hơn 1.57.4.)
- **Truy cập EC2 qua SSM tunnel (HTTP trên `localhost:7007`):** không mở port 7007 ra Internet để tránh gửi OAuth token qua HTTP công khai; image vẫn giữ `upgrade-insecure-requests: false` và `insecureContextPolyfill.ts` cho trường hợp HTTP nội bộ. Triển khai production thật với domain có TLS có thể bỏ cả hai.
- **Ngoài phạm vi Buổi 7:** lỗi AI Executive Summary đôi khi bỏ sót finding Critical khi xếp ưu tiên (`compliance-engine/app/recommender/ai_recommender.py`) — tách thành PR riêng.

## Troubleshooting

Xem bảng Troubleshooting tổng hợp trong [`docs/SETUP.md`](../docs/SETUP.md). Xem log trên EC2 qua SSM Session Manager:

```bash
cd /opt/backstage && docker compose logs --tail 100 backstage
```
