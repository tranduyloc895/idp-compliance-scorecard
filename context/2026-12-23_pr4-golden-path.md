# PR 4 — Golden Path Template (Go distroless), Chart Hardening, Shared CI & OIDC `golden/*`

**Ngày:** 2026-12-23
**Thành phần:** backstage, gitops, microservices, infrastructure
**Loại:** feature

## Mô tả

Hoàn tất PR 4 (`feat/golden-path`, audit #27, quyết định D1–D3 trong `docs/plans/idp-core-completion.md`) để Backstage Golden Path Template có thể scaffold một microservice Go mới trong monorepo, mở 1 PR duy nhất gồm source + GitOps, tự kiểm 8 policy Kyverno trên PR, tự tạo ECR repo `golden/<name>` khi merge, build/scan Trivy `CRITICAL,HIGH`, đẩy image, cập nhật tag GitOps và tự đăng ký vào Backstage Catalog.

## Các file đã thay đổi

- `idp-gitops/charts/microservice/values.yaml`, `templates/_helpers.tpl`, `templates/deployment.yaml` — thêm tuỳ chọn mặc định tắt: `versionLabel`, `podSecurityContext`, `securityContext`, `tmpVolume.enabled`; kiểm chứng `helm template` của 5 service Retail Store trước và sau giống hệt từng byte.
- `backstage/templates/new-microservice/template.yaml` — viết lại theo D1/D3 (Go-only, regex DNS-1123 cho `serviceName`, render vào `./pr-payload`, `publish:github:pull-request` với `sourcePath: ./pr-payload`, `update: true`).
- `backstage/templates/new-microservice/skeleton/**` — xoá skeleton đa ngôn ngữ cũ (`Dockerfile`, `README.md`, `catalog-info.yaml`, `.github/workflows/ci.yml`); tạo cây monorepo gồm:
  - `idp-microservices/golden/${{ values.serviceName }}/{go.mod,main.go,main_test.go,Dockerfile,README.md,catalog-info.yaml}` (Go 1.26 stdlib `/`, `/health`, `/metrics`, unit test, `golang:1.26-alpine` → `gcr.io/distroless/static-debian12:nonroot`, annotation `argocd/app-name: golden-<name>` và `idp.compliance/workload: golden-path/<name>`).
  - `idp-gitops/golden/${{ values.serviceName }}/values.yaml` (namespace `golden-path`, `cpu: 64m`, `runAsNonRoot`, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `tmpVolume.enabled: true`, `versionLabel: "0.1.0"`).
  - `idp-gitops/argocd/golden-${{ values.serviceName }}-application.yml` (`CreateNamespace=true`, `sync-wave: "10"`, multi-source `$values/idp-gitops/apps/image-registry.yaml` + `$values/idp-gitops/golden/<name>/values.yaml`).
- `.github/workflows/_build-push.yml` — thêm input tuỳ chọn `ecr_prefix` (mặc định `retail-store`) và `trivy_severity` (mặc định `CRITICAL`), giữ nguyên hành vi cũ cho 5 service Retail Store, compliance-engine và backstage.
- `.github/workflows/ci-golden-path.yml` — workflow dùng chung kích hoạt theo path `idp-microservices/golden/**` hoặc `workflow_dispatch`: `discover` → `ensure-ecr` (tạo repo `golden/<name>` với `scanOnPush=true`, `AES256`, lifecycle policy) → gọi `_build-push.yml` (`ecr_prefix: golden`, `trivy_gate: true`, `trivy_severity: "CRITICAL,HIGH"`, `update_gitops: true`).
- `infrastructure/04-oidc/main.tf` — thêm `data "aws_caller_identity" "current"` và statement `ECRGoldenPath` cấp quyền tạo repo, đặt lifecycle, tag và push/pull chỉ trên `arn:aws:ecr:<region>:<account>:repository/golden/*` (chưa apply, chờ xác nhận người dùng với output `terraform plan`: `0 to add, 1 to change, 0 to destroy`).
- `scripts/ci-set-image.sh`, `scripts/k8s-render-check.sh`, `scripts/aws-up.sh` — mở rộng hỗ trợ các service dưới `idp-gitops/golden/*/values.yaml` và ECR prefix `golden/*` (preflight `aws-up.sh` từ chối tag `bootstrap`).
- `.github/workflows/validate.yml` — job `kyverno-policies` cài `helm` và chạy `kyverno apply` 8 policy (9 rules) lên skeleton Golden Path và mọi `idp-gitops/golden/*/values.yaml`; job `backstage-e2e` thêm bước Trivy gate (`CRITICAL,HIGH`, `ignore-unfixed: true`) trên image `golden-skeleton:ci`.
- `backstage/app-config.ec2.yaml`, `backstage/app-config.guest.yaml`, `backstage/app-config.local.example.yaml` — thêm catalog URL wildcard `idp-microservices/golden/*/catalog-info.yaml` (kèm giữ lại location gốc `all.yaml`) chỉ ở lớp EC2 và mẫu local; thêm `integrations.github[].token: ${GITHUB_SCAFFOLDER_TOKEN}` ở lớp guest (bỏ qua khi unset) để `publish:github:pull-request` chạy dry-run trong CI không cần gọi GitHub.
- `scripts/backstage-e2e.sh` — thêm bước `3e`: gọi `POST /api/scaffolder/v2/dry-run`, kiểm chứng toàn bộ file sinh ra chỉ nằm trong 3 đường dẫn hợp lệ, kiểm `$values` không bị hỏng, build Docker image `golden-skeleton:ci` (chạy `go test`), chạy container với `--read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges --user 65532:65532` và kiểm `/health`, `/`, `/metrics`.
- `backstage/packages/app/e2e-tests/app.test.ts` — sửa điều kiện tranh chấp bất đồng bộ (chờ `entity-compliance-score` hiển thị trước khi đọc `expectedUiScore`/`expectedCatalogScore` do `entity-compliance-workload` hiển thị ngay khi card đang tải).

## Kiểm chứng

- `bash scripts/validate-local.sh placeholders yaml sh tf py`: PASS 5/5 (199 pytest, terraform fmt/validate/tflint tất cả 6 module).
- `helm template` (v3.16.3, WSL) cho 5 service Retail Store trước và sau sửa chart: giống hệt từng byte.
- `terraform plan` (read-only) cho `infrastructure/04-oidc` trong WSL: `Plan: 0 to add, 1 to change, 0 to destroy` (cập nhật in-place `aws_iam_role_policy.ecr_push`, thêm `Sid = "ECRGoldenPath"` cho `repository/golden/*`).
- Backstage `ConfigSources` trong WSL: kiểm loading hợp lệ cả 3 trường hợp `guest-no-token`, `guest-with-token`, và `ec2`.

## Ghi chú / Vấn đề còn lại

- Cần người dùng duyệt `terraform plan` của `infrastructure/04-oidc` trước khi chạy `terraform apply` (chỉ apply 1 lần theo D2).
- Cần người dùng duyệt merge PR 4 sau khi CI `validate` xanh trước khi sang Bước 5 (chạy thử thật OAuth + Golden Path `demo` ở WSL).

