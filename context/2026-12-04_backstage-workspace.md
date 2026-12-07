# Buổi Backstage: scaffold workspace, gắn plugin compliance-scorecard, image CI cho EC2

**Ngày:** 2026-12-04
**Thành phần:** backstage, infrastructure, other (CI, scripts)
**Loại:** feature

## Mô tả
Làm theo `docs/plans/backstage-session-prompt.md`. Sửa vấn đề #22 từ audit (workspace Backstage chưa có), làm tiếp #24 (EC2 → engine) và kiểm lại #23, #25, #26 và contract 5.1 phía plugin.

### Phạm vi người dùng chốt
- Backstage chạy trên **EC2 như thiết kế**. Image build ở CI, push lên repo ECR mới `retail-store/backstage`; EC2 chỉ pull.
- Thêm **job CI e2e dashboard** chạy trước khi tốn tiền AWS.
- Release **1.57.4**, template **legacy-app**.
- Đăng nhập **guest**. **#27 ngoài phạm vi.**
- **Giữ** workload A ở trạng thái đã sửa.

### Version và môi trường
- Backstage **1.57.4** (release mới nhất, 2026-11-27): `create-app` 0.9.4 `--legacy` (ra 1.57.0), sau đó `backstage-cli versions:bump --release 1.57.4`.
- Template yêu cầu Node `^24.15 || ^26.13`. Đã cài **Node 24.23.0** vào WSL `~/tools/node24` (tarball nodejs.org, kiểm sha256). Node 20.18 trên Windows giữ nguyên.
- **Yarn 4.13.0** qua corepack, `nodeLinker: node-modules`.
- `yarn install` chạy trên filesystem Linux của WSL (`~/work/idp-backstage`, rsync từ repo, chép `yarn.lock`/`package.json` về), vì `/mnt/c` chậm. Thời gian 110s lần đầu, node_modules 1,7 GB.
- `cpu-features` (dependency tùy chọn của `ssh2`) không build được vì WSL không có gcc. Không ảnh hưởng.
- Lý do chọn legacy-app: plugin viết theo kiểu cũ (`createPlugin`, `createRoutableExtension`, card trên `EntityPage`). Template `default-app` dùng new frontend system, sẽ phải viết lại extension.

### Thay đổi phá vỡ đã gặp
- **Proxy backend mới yêu cầu token người dùng.** Plugin cũ gọi `window.fetch('/api/proxy/...')` → 401. Đã chuyển sang `complianceApiRef` + `ComplianceClient({ discoveryApi, fetchApi })`, đăng ký bằng `createApiFactory` trong `plugin.ts`.
- `EntityComplianceCard` trước là routable extension dùng chung `rootRouteRef` với `CompliancePage`. Đã đổi thành component extension.
- React 17 → 18, `core-components` 0.14 → 0.18, JSX transform mới: bỏ `import React` không dùng (tsc `noUnusedLocals`).
- **Output backend thật** của `backstage-cli package build` là `packages/backend/dist/{skeleton,bundle}.tar.gz`, không có `dist/index.js` như Dockerfile cũ giả định (#22). Entry trong image là `node packages/backend`.
- Health endpoint của backend mới là `/.backstage/health/v1/readiness`, không phải `/api/health`.
- Guest provider ngoài development cần `dangerouslyAllowOutsideDevelopment: true`.

### Dashboard (DoD 3)
- `WorkloadScoresPanel` hiển thị:
  - điểm hạ tầng (kube-bench);
  - điểm từng workload trong `compliance.workloadNamespace` (mặc định `compliance-test`);
  - domain không `ok` hiện "—" kèm trạng thái;
  - chip coverage khi `valid=false`.
- Bấm một workload → `GET /findings?namespace=&workload=`.
- Recommendation rule-based hiển thị `rule_id`, title, fix, YAML. Đổi finding thì bỏ kết quả cũ.

## Các file đã thay đổi
- `backstage/`:
  - **Mới từ scaffold:** `package.json`, `yarn.lock`, `.yarnrc.yml`, `.yarn/releases/`, `backstage.json`, `tsconfig.json`, `.eslintrc.js`, `.eslintignore`, `.prettierignore`, `playwright.config.ts`, `packages/app`, `packages/backend` (bỏ `packages/backend/Dockerfile` của scaffold).
  - **Merge tay:**
    - `app-config.yaml`: dev dùng SQLite, guest, proxy, catalog `../../catalog/all.yaml`. Bỏ cấu hình ArgoCD vì chưa cài plugin ArgoCD.
    - `app-config.production.yaml`: pg, `BACKSTAGE_BASE_URL`, guest.
    - `.gitignore`.
  - **Viết lại:** `Dockerfile` (multi-stage), `.dockerignore`, `docker-compose.yml`, `.env.example`, `scripts/deploy.sh` (đổi image qua SSM Run Command).
  - **Mới:** `catalog/org.yaml` (Group `platform-team`, #25 một phần), `packages/app/e2e-tests/app.test.ts`.
  - **Plugin:**
    - `package.json`: deps 1.57, React 18 làm peer, `configSchema`.
    - `config.d.ts`, `src/api/ref.ts`, `ComplianceClient.ts`, `ComplianceApi.ts` (`FindingsQuery`), `plugin.ts`, `index.ts`, các hook.
    - Component mới `WorkloadScoresPanel`.
    - Xoá `package-lock.json`, `tsconfig.json`, `tsconfig.typecheck.json`.
- `.github/workflows/validate.yml`:
  - job `tsc` → `backstage` (install `--immutable`, tsc, build:backend, contract build);
  - job mới `backstage-e2e`;
  - engine-smoke build adapter bằng `typescript@5.9.3`.
- `.github/workflows/ci-backstage.yml` (mới), `_build-push.yml` (mô tả).
- `scripts/backstage-e2e.sh` (mới), `scripts/validate-local.sh`, `scripts/aws-up.sh`.
- `infrastructure/03-ecr/ecr.tf` (repo `backstage`), `04-oidc/main.tf` (comment), `05-backstage-ec2/{main.tf,variables.tf,userdata.sh.tftpl}` (xoá `userdata.sh`).

## Ghi chú / Vấn đề còn lại

### Kết quả kiểm trong CI (fixture engine, chưa phải EKS)
- Job `backstage-e2e` dựng engine bằng fixture (`engine-smoke.sh`) và Backstage bằng image build trong CI, rồi chạy Playwright trên Chromium.
- Dashboard hiển thị:
  - cluster 35 (Poor);
  - infrastructure 55.00;
  - workload A 0.00, B 100.00, C 34.49;
  - lọc theo workload;
  - recommendation rule SC-002.
- Proxy trả 200 cho mọi request, trừ `/ai/summary` trả 503 (không có `GEMINI_API_KEY`, đúng thiết kế).
- Card trên trang entity `ui` hiện 35/100.
- Evidence: `docs/evidence/backstage/20261204T095027Z-ci-e2e/` (run 47310276590, 20/20 PASS).

### Lỗi tìm được khi xem ảnh chụp, đã sửa
- **Bảng findings khó đọc:** hàng lẻ nền trắng, chữ mờ do theme sáng của Backstage. Đã ép màu cho từng hàng bằng `&&`.
- **Test entity pass nhầm:** test cũ khớp chữ "Compliance" trong sidebar nên pass dù card chưa render. Giờ test chờ request `/scores` trả 200 và testid `entity-compliance-score`.
- **Tiêu đề khó đọc:** "Domain Breakdown" và "Score Trend" có màu tối trên nền tối.
- **Readiness không bao giờ lên:** GitHub integration nhận token rỗng nên backend dừng khi khởi động.

### Còn lại
- **Recommendation cho finding Trivy CVE (SC-002)** đính kèm YAML mẫu `disallow-latest-tag`, không khớp với CVE. Lỗi nằm ở `compliance-engine/app/recommender` (chọn template), ngoài phạm vi Backstage; cần sửa ở buổi engine.
- **Image Backstage khoảng 1.11 GB:** chạy được trên t3.medium nhưng pull lần đầu chậm.
- **Template `new-microservice`:** hiện trong Create, nhưng chạy thật cần GitHub token/OAuth (#25, #27, ngoài phạm vi).
- **Guest auth** chỉ dùng cho lab (`dangerouslyAllowOutsideDevelopment`).
- **EKS/EC2:** xem phần bổ sung bên dưới sau khi chạy `aws-up --with-backstage`.

### Bổ sung 2026-12-07
- PR #14 đã mở, CI xanh; chưa merge.
- Đã apply lớp nền:
  - `03-ecr`: tạo repo `retail-store/backstage` và lifecycle policy (2 added).
  - `04-oidc`: thêm ARN repo mới vào quyền push của role CI (1 changed).
  - Plan lại cả hai module: No changes.
- Chưa có image Backstage trong ECR (repo 0 image) cho đến khi merge PR #14.
- Nhật ký lệnh: `context/2026-11-15_testable-rebuild-progress.md`, mục "2026-12-07".

### Bổ sung 2026-12-07 (sau merge)
- PR #14 merge `83ec480`; PR #15 merge `db2b62c`.
- **Trivy gate chặn image đầu tiên:** `tar` 6.2.1 (CVE-2026-59873) đi kèm `node-gyp@^10` của scaffold. Sửa bằng `node-gyp ^13.1.0` (PR #15). Image `retail-store/backstage:db2b62c` đã có trong ECR.
- **Race trong `scripts/backstage-e2e.sh`:** readiness không chờ catalog nạp xong, nên kiểm catalog có thể ra 0 entity trên runner nhanh. Sửa ở PR #16 (chưa merge).
- **Bài học:** job e2e trong `validate` quét Trivy report-only, nên CRITICAL chỉ lộ ra sau khi merge. Nên bật cùng mức gate cho image Backstage trong `validate`.
- `aws-up.sh --dry-run --with-backstage` exit 0 (evidence `docs/evidence/aws/20261207T023631Z-up/`). `05-backstage-ec2` chưa được plan với AWS thật.

### Kết thúc phiên 2026-12-07
- PR #16 merge `ed5d583` (e2e chờ catalog nạp xong). Không PR mở, chỉ còn nhánh `main`.
- AWS: không có tài nguyên tính tiền theo giờ; ECR có `retail-store/backstage:db2b62c`.
- Chưa làm: chạy trên EKS/EC2 (DoD 6), viết lại `docs/SETUP.md` và `backstage/README.md`, bảng trạng thái #22–#26 và 5.1.
- Prompt phiên tiếp theo: `docs/plans/backstage-session-2-prompt.md`.

