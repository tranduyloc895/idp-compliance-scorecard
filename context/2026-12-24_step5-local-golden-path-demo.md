# Bước 5 — Chạy thử thật Backstage OAuth + Golden Path (`demo`) ở local WSL

**Ngày:** 2026-12-24
**Thành phần:** backstage, microservices, gitops, infrastructure
**Loại:** experiment

## Mô tả

Hoàn tất Bước 5 trong `docs/plans/idp-core-completion.md` sau khi merge PR #29 (`6acf54b`) và chạy `terraform apply` cho `infrastructure/04-oidc` (`0 added, 1 changed, 0 destroyed`, bổ sung statement `ECRGoldenPath` cho `repository/golden/*`):

1. Chạy Backstage local (`yarn start` trong WSL, frontend `:3000`, backend `:7007`, `app-config.local.yaml` nạp 3 secret từ `scripts/secrets.env`).
2. Đăng nhập GitHub OAuth thật (app `IDP Portal Retail Store`): `/settings` hiển thị đúng `User Entity: Tran Duy Loc` và `Ownership Entities: Tran Duy Loc, Platform Team`.
3. Tab **CI/CD** của `Component/ui` hiển thị các GitHub Actions workflow runs thật từ `tranduyloc895/idp-compliance-scorecard`.
4. Chạy template `Create a New Microservice` tạo service `demo` → mở PR #30 (`feat(golden): onboard demo`, đúng 8 file trong 3 đường dẫn hợp lệ).
5. CI `validate` trên PR #30 PASS 17/17 jobs (`kyverno-policies`: `golden-demo: pass=9, fail=0`; `k8s-manifests`: `golden-path 64m CPU / 64Mi RAM`, tổng `3022m / 3860m = 78%`).
6. Merge PR #30 (`af35719`), xoá nhánh `golden/demo` → `CI — Golden Path` (run `51496722048`) tự tạo ECR repo `golden/demo` + lifecycle policy (7s), chạy `go test` (3/3 PASS), quét Trivy gate `CRITICAL,HIGH` (0 CVE trên `debian 12.15` & `gobinary`), push `golden/demo:af35719`, ghi tag vào `idp-gitops/golden/demo/values.yaml` (`73e2a6f`).
7. Backstage Catalog tự động phát hiện `Component/demo` từ URL wildcard `idp-microservices/golden/*/catalog-info.yaml` (tổng 6 component trong Catalog).
8. Build lại `CI — workload-b` (run `51496744574`, tag `af35719-4`) và chạy `aws-up.sh --dry-run --with-backstage` PASS 100% preflight (9/9 image trong ECR, đủ SSM params) trước khi bắt đầu Lab 7 trên EKS.

## Các file đã thay đổi

- `docs/evidence/backstage/20261224T0247Z-golden-path-local/01-github-oauth-settings.jpg` — ảnh `/settings` sau đăng nhập GitHub OAuth thật
- `docs/evidence/backstage/20261224T0247Z-golden-path-local/02-ui-cicd-github-actions.jpg` — ảnh tab CI/CD của `ui` với workflow runs thật
- `docs/evidence/backstage/20261224T0247Z-golden-path-local/03-scaffolder-demo-pr30.jpg` — ảnh Scaffolder tạo PR #30 thành công
- `docs/evidence/backstage/20261224T0247Z-golden-path-local/catalog-demo-entity.json` — payload entity `Component/demo` tự phát hiện trong Catalog
- `docs/evidence/backstage/20261224T0247Z-golden-path-local/README.md` — tổng hợp bằng chứng Bước 5

## Ghi chú / Vấn đề còn lại

- Bước 5 đạt 100%; chuyển sang Bước 6 (Lab 7 trên EKS).
- Chưa commit/push các file bằng chứng Bước 5 lên `main` (sẽ kiểm `check-placeholders.sh` và gom cùng báo cáo sau khi xong hoặc hỏi xác nhận trước khi push lên `main`).

