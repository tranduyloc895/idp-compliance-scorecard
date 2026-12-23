# Buổi 7 — Hoàn tất IDP Core (Backstage Portal + Self-Service) — lập 2026-12-23

File này tự đủ: bối cảnh, quyết định, việc cần làm, điều kiện xong và quy tắc. Nó thay mục "Chuyển sang buổi 7" trong `lab-6-session-prompt.md`; chỗ nào khác nhau thì theo file này.

Phạm vi: đề cương 2.2 (IDP Core), 4.1.3, nửa đầu 3.3.3; audit #25 và #27.

## Prompt để dán

```text
Làm buổi 7: hoàn tất IDP Core. Đọc docs/plans/idp-core-completion.md và làm đúng theo file đó.
Tôi đồng ý các quyết định D1–D5 trong mục 3.

Bắt đầu bằng mục 5 (Nắm context), tóm tắt 5–8 dòng, rồi làm Bước 0 và PR 1.
Xong mỗi PR thì dừng, báo theo mẫu ở mục 9 và chờ tôi trả lời.
Hỏi tôi trước khi: merge, push code lên main, terraform apply, ghi SSM, tạo hay huỷ tài nguyên AWS.
Không đọc, in hay ghi giá trị secret. Không báo "xong" hay ghi phần trăm khi chưa có bằng chứng kèm đường dẫn file.

Đã tạo OAuth App, PAT và điền scripts/secrets.env: <rồi / chưa>
Đã cài session-manager-plugin trong WSL: <rồi / chưa>
```

## 1. "100%" nghĩa là gì

Đề cương 4.1.3: *"cài đặt Backstage với GitHub auth và PostgreSQL catalog; đăng ký 5 Retail Store services vào Software Catalog; tích hợp ArgoCD/GitHub plugins; thiết kế và cài đặt Golden Path Template"*.

| # | Đầu việc | Hiện trạng (kiểm 2026-12-23) | Xong khi có bằng chứng |
|---|---|---|---|
| 1 | Backstage + PostgreSQL | Đạt trên EC2 | Đã có (lab 4, 5, 6) |
| 2 | GitHub auth | Chưa. Backend chưa nạp module `github-provider` (đã có trong `package.json`), chưa có User entity | Ảnh đăng nhập GitHub trên EC2, trang Settings hiện đúng user và Group |
| 3 | 5 service trong catalog | Một phần. Link và `github.com/project-slug` trỏ tới repo `idp-microservices`, `idp-gitops` không tồn tại | Link mở được; tab CI/CD có dữ liệu thật |
| 4 | Plugin Argo CD và GitHub | Chưa cài. Tab CI/CD là trang trống mẫu | Trang entity hiện Synced/Healthy và workflow run thật |
| 5 | Golden Path từ scaffold đến deploy | Chưa. Template chỉ hiện ở `/create` | Service tạo từ `/create` chạy trên EKS và có điểm riêng trên trang entity |

## 2. Vì sao template hiện tại không chạy được

- Skeleton không có source: Dockerfile `COPY` các file `go.mod`, `pom.xml`, `package.json` không tồn tại.
- Bước `publish:github:pull-request` không có `sourcePath` nên lấy cả workspace. PR sẽ **ghi đè `README.md` ở gốc monorepo**, thêm `Dockerfile` và workflow vào gốc, và không có Helm values hay Application như mô tả PR nói. **Không chạy template này trước khi PR 4 xong.**
- Template tạo repo mới, nhưng role CI chỉ tin monorepo; repo mới không có secret `AWS_ROLE_ARN` và không có ECR repo.
- `charts/microservice` không render `securityContext` và nhãn `app.kubernetes.io/version`. Các service UI, cart, catalog, checkout, orders dùng chart này đều đạt 16.41 Poor ở lab 6, nên service Golden Path cũng sẽ Poor nếu giữ nguyên chart.

## 3. Quyết định (có hiệu lực khi người dùng dán prompt ở trên)

| Mã | Quyết định | Lý do |
|---|---|---|
| D1 | Service mới nằm **trong monorepo**, một PR chứa cả source và GitOps. Không dùng `publish:github` | Đúng quyết định #1 trong `testable-rebuild.md`; không mở thêm trust OIDC, không chép secret sang repo mới |
| D2 | **CI tự tạo ECR repo**, role chỉ có quyền trên prefix `golden/*` | `terraform apply` module 04 một lần, không phải mỗi service một lần |
| D3 | Skeleton **Go**, image distroless nonroot. Chỉ một ngôn ngữ | Image nhỏ, ít CVE, build nhanh; audit mục 7 |
| D4 | **Tắt guest trên EC2**, giữ cho CI và local | Có OAuth mà vẫn mở guest thì đăng nhập không có ý nghĩa |
| D5 | Vào Backstage EC2 bằng **SSM tunnel** tới `http://localhost:7007`; không mở port 7007 | Plugin GitHub xin token scope `repo`, đi HTTP qua Internet thì lộ token. Callback OAuth cố định, không phải sửa khi Elastic IP đổi |

## 4. Người dùng chuẩn bị (cần trước PR 2)

1. **OAuth App** (GitHub → Settings → Developer settings → OAuth Apps): homepage `http://localhost:7007`, callback `http://localhost:7007/api/auth/github/handler/frame`.
2. **Fine-grained PAT** chỉ cho repo `idp-compliance-scorecard`: Contents và Pull requests là Read and write, hạn ngắn. Không cấp quyền Workflows: service mới dùng chung một workflow có sẵn, nên PR của template không được chứa file trong `.github/workflows/`.
3. Tự điền vào `scripts/secrets.env`: `GITHUB_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_SECRET`, `GITHUB_SCAFFOLDER_TOKEN`.
4. Cài `session-manager-plugin` trong WSL (hiện chưa có), cần trước lab.

## 5. Nắm context

1. `CLAUDE.md`, `GEMINI.md`.
2. `backstage/README.md`; `docs/SETUP.md` mục "Backstage trên EC2" và Troubleshooting.
3. `context/2026-12-04_backstage-workspace.md`, `context/2026-12-07_backstage-ec2-first-run.md`, `context/2026-12-23_idp-core-plan.md`.
4. `docs/plans/lab-6-session-prompt.md`: mục "Quy tắc" và "Bài học môi trường".
5. Chỉ đọc: `git status`, `gh pr list`, `gh run list --limit 6`.

## 6. Các bước

### Bước 0 — Đóng lab 6
`aws-down.sh` đã xong lúc 2026-12-23T04:20Z; kiểm độc lập lúc 04:21Z không còn EKS, EC2, NAT, EIP, ELB, VPC, EBS (`docs/evidence/aws/20261223T035658Z-down/independent-check.txt`).
- [ ] `idp-gitops/experiments/workload-a-poor/deployment.yaml`: bản local còn nhãn `app.kubernetes.io/version` của vòng khắc phục, trong khi `HEAD` đã revert. Trả về bản `HEAD`. Nếu lỡ commit, A thành 36.28 thay vì 31.15. **Không dùng `git add -A`.**
- [ ] Evidence lab 6: xoá hoặc chú thích `trivy-401-check.txt` (12 dòng "401" là dương tính giả, khớp chuỗi trong account `602401143452` của AWS). Thay `q1-api-analysis.txt` (đang ra `count=0`, script phân tích đọc sai cấu trúc) bằng kết quả đúng.
- [ ] Che account id và IP public, chạy `scripts/check-placeholders.sh`, rồi commit evidence cùng tài liệu.
- [ ] Viết context log lab 6, cập nhật `CLAUDE.md`. Ghi rõ điểm rubric Tầng 2 **do model AI chấm**, chưa có người chấm tay.

### PR 1 — `feat/backstage-catalog-entity-score` (không cần secret hay AWS)
- [ ] `backstage/catalog/*.yaml`: link và `project-slug` về `tranduyloc895/idp-compliance-scorecard`, đường dẫn `idp-microservices/src/<service>`; link CI trỏ đúng `ci-<service>.yml`.
- [ ] Thêm User `tranduyloc895` thuộc `platform-team` trong `catalog/org.yaml`.
- [ ] Annotation `idp.compliance/workload: <namespace>/<deployment>` cho 5 service. Entity `catalog-svc` ứng với deployment `catalog`.
- [ ] `EntityComplianceCard`: đọc annotation, gọi `/scores/workloads?namespace=<ns>`, hiện điểm của đúng workload. Không có điểm thì hiện "chưa có dữ liệu", **không** thay bằng điểm cluster. Giữ cách hiện scan không hợp lệ.
- [ ] E2E: card khớp điểm engine của workload tương ứng; không còn link tới repo cũ. Test hiện tại đang chờ request `/scores` ở trang entity, cần sửa theo.

### PR 2 — `feat/backstage-github-auth` (#25)
- [ ] Hai lớp cấu hình: `app-config.guest.yaml` (CI, local) và `app-config.ec2.yaml` (GitHub). Chuyển `dangerouslyAllowOutsideDevelopment` ra khỏi `app-config.production.yaml`. Dockerfile copy cả hai; compose chọn lớp bằng biến môi trường.
- [ ] Backend nạp `@backstage/plugin-auth-backend-module-github-provider`. Lớp EC2 đặt `auth.environment: production`, provider `github.production`, resolver `usernameMatchingUserEntityName`. Không dùng `dangerouslyAllowSignInWithoutUserInCatalog`.
- [ ] `SignInPage` hiện nút GitHub khi có provider, hiện guest khi lớp cấu hình cho phép.
- [ ] `integrations.github` nhận token scaffolder. Biến môi trường rỗng (`""`) làm backend dừng khi khởi động.
- [ ] `ssm-put-secrets.sh` và `secrets.env.example`: thêm `backstage/github-client-id`, `backstage/github-client-secret`, `backstage/scaffolder-token` (tuỳ chọn) và `backstage/service-token` (tự sinh).
- [ ] `userdata.sh.tftpl`, `docker-compose.yml`: đọc các tham số trên. Thiếu tham số thì dừng với thông báo rõ, không âm thầm quay về guest.
- [ ] D5: `BACKSTAGE_BASE_URL=http://localhost:7007`; `allowed_http_cidrs` rỗng; script `scripts/backstage-tunnel.sh`. `aws-up.sh` đang chờ readiness qua Elastic IP và lấy token guest: đổi sang kiểm qua tunnel (hoặc SSM Run Command) với token tĩnh `backend.auth.externalAccess`.
- [ ] `@backstage-community/plugin-github-actions` **1.7.1**. Bản 1.8.0 cần Backstage mới hơn 1.57.4. Plugin chỉ đọc `project-slug` và liệt kê run của **cả repo**, không lọc theo workflow: ghi vào hạn chế, dùng link `ci-<service>.yml` ở catalog để bù.
- [ ] CI: e2e guest vẫn xanh; thêm bước khởi động image với lớp EC2 và giá trị giả, kiểm readiness 200, `/api/auth/guest/refresh` bị từ chối, `/api/auth/github/start` chuyển hướng tới GitHub.

### PR 3 — `feat/backstage-argocd-plugin`
- [ ] Frontend `@backstage-community/plugin-argocd` **3.3.0** (import từ `/legacy`), backend `@backstage-community/plugin-argocd-backend` **1.9.0**. Dependency của hai bản này khớp version đang khoá trong `yarn.lock`.
- [ ] Overview có `ArgocdDeploymentSummary`, tab CI/CD có `ArgocdDeploymentLifecycle`, bọc bằng `isArgocdConfigured`.
- [ ] Argo CD (`02-cluster-eks/argocd.tf`): account `backstage` chỉ có `apiKey`, RBAC chỉ `applications, get`.
- [ ] Service internal LB cho `argocd-server` (thêm khoảng $0.025/giờ), đặt trong GitOps. Sửa ghi chú "LoadBalancer DUY NHẤT" ở `service-internal-lb.yaml` và SETUP.
- [ ] `aws-up.sh`: sau khi Argo Healthy và trước khi dựng EC2, sinh token cho account `backstage`, ghi SSM SecureString `backstage/argocd-token` và URL LB. Không in token.
- [ ] CI: backend khởi động được khi **không** có cấu hình Argo CD; e2e với Argo CD giả trả fixture, card hiện Synced/Healthy.

### PR 4 — `feat/golden-path` (#27)
- [ ] `charts/microservice`: thêm `podSecurityContext`, `securityContext`, `versionLabel`, volume `/tmp`. Mặc định tắt. Kiểm chứng: `helm template` của 5 service trước và sau **giống hệt nhau**, để điểm đã đo không đổi.
- [ ] Skeleton Go: `/health`, `/metrics`, unit test, Dockerfile distroless nonroot chạy được với `readOnlyRootFilesystem`, `catalog-info.yaml` có annotation Argo CD và compliance. Dùng bản Go còn được hỗ trợ (`golang:1.22` trong skeleton cũ đã quá cũ; `1.26-alpine` còn được cập nhật 2026-12-17). Xoá phần Java, NestJS và `ci.yml` cũ của skeleton.
- [ ] Skeleton xếp theo đúng cây thư mục của repo, render vào thư mục con, PR lấy bằng `sourcePath`. PR chỉ được chứa ba đường dẫn:
  - `idp-microservices/golden/<name>/`
  - `idp-gitops/golden/<name>/values.yaml`
  - `idp-gitops/argocd/golden-<name>-application.yml` (namespace `golden-path`, `CreateNamespace=true`; tách khỏi `retail-store` để điểm namespace đó không đổi)
- [ ] Workflow dùng chung `ci-golden-path.yml` (path `idp-microservices/golden/**`): tìm service đổi → tạo ECR repo `golden/<name>` nếu chưa có → gọi `_build-push.yml` → ghi tag. `_build-push.yml` cần thêm input cho prefix ECR và mức chặn Trivy (CRITICAL,HIGH); mặc định giữ hành vi cũ.
- [ ] `04-oidc`: quyền tạo repo, đặt lifecycle và push/pull chỉ trên `golden/*`. Gửi output `terraform plan`, **chờ người dùng đồng ý rồi mới apply**.
- [ ] `validate`: render mọi service trong `idp-gitops/golden/` và chạy 8 policy Kyverno. Có vi phạm thì PR đỏ.
- [ ] `ci-set-image.sh`, `k8s-render-check.sh`, preflight `aws-up.sh`: nhận service Golden Path (hiện ghi cứng 5 tên).
- [ ] Catalog đọc `https://github.com/tranduyloc895/idp-compliance-scorecard/blob/main/idp-microservices/golden/*/catalog-info.yaml`, chỉ trong lớp EC2 và local. E2E đang kiểm đúng 5 component. Mảng `locations` ở lớp sau **thay thế** lớp trước, nên phải ghi lại cả location gốc.
- [ ] CI: gọi API dry-run của scaffolder, kiểm danh sách file sinh ra chỉ nằm trong ba đường dẫn trên; build và chạy image skeleton, gọi `/health`.

### Bước 5 — Chạy thử thật ở WSL (chưa cần cluster)
Chạy `yarn start`: giao diện ở `http://localhost:3000`, backend ở `:7007`, nên callback OAuth giống EC2. Cấu hình GitHub cho môi trường `development` để trong `app-config.local.yaml` (git ignore), đọc secret từ biến môi trường. Không có engine và Argo CD nên hai card đó báo thiếu dữ liệu là đúng.
- [ ] Đăng nhập GitHub thật; tab CI/CD hiện workflow run thật.
- [ ] Chạy template tạo `demo` → PR thật → `validate` xanh → người dùng merge → CI push image và ghi tag → service xuất hiện trong catalog.
- [ ] Lưu ảnh và link PR, run vào `docs/evidence/backstage/<timestamp>-golden-path-local/`.

### Bước 6 — Lab 7 trên EKS
Theo số đo lab 6: Backstage sẵn sàng sau khoảng 33 phút, smoke xong ở phút 48, huỷ khoảng 25–30 phút. Ước tính cả buổi 2,5 giờ, dưới $1.5.

Trước lab: build lại workload B và service `demo` để lấy bản vá mới; `aws-up.sh --dry-run --with-backstage`; hỏi xác nhận.
- [ ] Hồi quy: `smoke.sh` PASS; so A/B/C với 31.15 / 100 / 40.64. A dùng `nginx:latest` nên có thể lệch nếu image đổi: ghi digest, không sửa công thức.
- [ ] Đăng nhập GitHub qua tunnel bằng browser thật; guest bị từ chối.
- [ ] Trang entity của 5 service: Argo CD Synced/Healthy, CI, điểm riêng khớp API engine.
- [ ] Tạo service **thứ hai** `live` từ `/create` trên EC2. Ghi mốc giờ: Create → PR → merge → CI xong → Argo Synced → Pod Ready → có điểm → hiện trên dashboard.
- [ ] Điểm của `live`: **mục tiêu** ≥ 90, `valid=true`, `coverage=1.0`. Không đạt thì báo số thật và nguyên nhân.
- [ ] Vòng 3.3.3 trên chính `live`: commit tắt `readOnlyRootFilesystem` → điểm giảm → lấy khuyến nghị rule và AI → sửa qua GitOps → điểm trở lại. Hỏi trước mỗi lần push.
- [ ] Đo cho đề cương 3.3.4: uptime của pod và mức dùng CPU, RAM của node trong buổi lab (Prometheus). Lúc lập plan chưa thấy số đo này trong `docs/evidence/`.
- [ ] Ảnh browser: đăng nhập, entity, `/create`, `/compliance` có AI Summary và AI Recommendation.
- [ ] `aws-down.sh`, kiểm độc lập. Hỏi trước khi gỡ `demo`, `live` khỏi GitOps và ECR; phải gỡ khỏi GitOps **trước** khi xoá ECR repo.

### Bước 7 — Tài liệu
- [ ] `docs/SETUP.md`, `backstage/README.md`, `backstage/scripts/setup-oauth.md` (đang ghi sai rằng Elastic IP không đổi), bảng trạng thái #25 và #27 trong `context/2026-11-15_testable-rebuild-progress.md`, `CLAUDE.md`, `graphify update .`.

## 7. Thứ tự và rủi ro

PR 1 → 2 → 3 → 4 → Bước 5 → lab. Mỗi PR một nhánh từ `main` mới nhất; xoá nhánh sau khi merge.

| Rủi ro | Cách xử lý |
|---|---|
| OAuth hỏng trong lab | Đã thử ở Bước 5 với cùng callback. Đường lùi: đổi lớp cấu hình sang guest qua SSM, có hỏi người dùng |
| Pod mới `ImagePullBackOff` vài phút | Bình thường: Application có trước image. Chỉ là lỗi nếu còn sau khi CI ghi tag |
| Trivy thấy CVE mới, điểm dưới 90 | Gate trong CI; build lại ngay trước lab |
| CPU request của 2 × t3.large gần đầy | `k8s-render-check.sh` kiểm ngân sách 85%; mỗi service Golden Path xin 64m |

## 8. Quy tắc

- Hỏi trước khi merge, push code lên `main`, `terraform apply`, ghi SSM, tạo hay huỷ tài nguyên AWS. Một lần đồng ý chỉ dùng cho đúng việc đó.
- File `.md` và evidence commit thẳng lên `main`; code đi qua PR.
- Không commit secret, account id, Elastic IP hay IP public. Token không được xuất hiện trong log, ảnh chụp hay evidence.
- Không đổi công thức chấm điểm, ngưỡng A/B/C hay manifest workload A/B/C.
- Không chỉnh test cho xanh bằng cách bỏ kiểm tra. Test đỏ thì báo nguyên nhân.
- Đổi API hoặc plugin compliance thì chạy `yarn contract:build` và `scripts/contract-check.mjs`.
- CI xanh chưa đủ cho dashboard: phải mở bằng browser thật.
- Mỗi thay đổi có context log `context/YYYY-MM-DD_<tên>.md`.
- **Ngoài phạm vi:** lỗi AI summary bỏ sót finding Critical (`compliance-engine/app/recommender/ai_recommender.py`). Việc này tách thành PR riêng, đừng sửa file đó trong buổi này.

## 9. Mẫu báo cáo sau mỗi PR và sau lab

| Việc | Đạt / Một phần / Chưa | Bằng chứng (đường dẫn file, link run, ảnh) |
|---|---|---|

Kèm: điều đã đổi so với plan và lý do; việc chưa kiểm được; quyết định cần người dùng chốt. Số dự kiến và số đo thật ghi tách nhau.
