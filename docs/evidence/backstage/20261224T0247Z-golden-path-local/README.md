# Bằng chứng Bước 5 — Backstage Local OAuth + Golden Path (`demo`)

**Thời điểm:** 2026-12-24T02:47Z – 03:05Z  
**Môi trường:** Backstage dev (`yarn start` trong WSL: frontend `http://localhost:3000`, backend `http://localhost:7007`, `app-config.local.yaml` với GitHub OAuth `development` + Fine-grained PAT). Không chạy EKS/Compliance Engine/Argo CD.

## 1. Ảnh chụp màn hình (browser thật)

- `01-github-oauth-settings.jpg` — Trang `/settings` sau khi đăng nhập GitHub OAuth thật (app `IDP Portal Retail Store`): hiện `User Entity: Tran Duy Loc` và `Ownership Entities: Tran Duy Loc, Platform Team`.
- `02-ui-cicd-github-actions.jpg` — Trang `Component/ui` tab **CI/CD**: hiển thị danh sách GitHub Actions workflow runs thật từ `tranduyloc895/idp-compliance-scorecard` (`CI — checkout`, `CI — backstage`, `CI — catalog`, `CI — orders`, `CI — ui`).
- `03-scaffolder-demo-pr30.jpg` — Trang chạy template `Create a New Microservice` (Task `44685e12-e00e-49c0-9a7c-c51a4cccae35`): cả 2 bước xanh (`Fetch Go Golden Path Skeleton` 4s, `Open Monorepo Pull Request` 10s), tạo PR #30.
- `catalog-demo-entity.json` — Entity `Component/demo` được Backstage Catalog tự động phát hiện từ location wildcard `url:https://github.com/tranduyloc895/idp-compliance-scorecard/blob/main/idp-microservices/golden/*/catalog-info.yaml` (tổng 6 component: `cart`, `catalog-svc`, `checkout`, `demo`, `orders`, `ui`; annotations `argocd/app-name: golden-demo`, `idp.compliance/workload: golden-path/demo`).

## 2. Pull Request & CI Runs

| Hạng mục | Kết quả | Đường dẫn / Bằng chứng |
|---|---|---|
| PR tạo từ Backstage `/create` | OPEN → MERGED (`af35719`), nhánh `golden/demo` đã xoá | https://github.com/tranduyloc895/idp-compliance-scorecard/pull/30 |
| Tập file trong PR #30 | Đúng 8 file thuộc 3 đường dẫn hợp lệ (`idp-microservices/golden/demo/*`, `idp-gitops/golden/demo/values.yaml`, `idp-gitops/argocd/golden-demo-application.yml`), không có `.github/workflows/` hay file gốc | `gh pr view 30 --json files` |
| CI `validate` trên PR #30 | **PASS 17/17 jobs**; `kyverno-policies`: `golden-demo: pass=9, fail=0`; `k8s-manifests`: `golden-path 64m CPU / 64Mi RAM`, tổng `3022m / 3860m = 78%` | https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/51494576351 |
| `CI — Golden Path` sau merge PR #30 | **PASS 4/4 jobs**: tự tạo ECR repo `golden/demo` + lifecycle policy (7s), `go test` PASS 3/3, build distroless nonroot, Trivy gate `CRITICAL,HIGH` (ignore-unfixed): `debian 12.15 = 0`, `gobinary = 0`, push image `golden/demo:af35719`, bot commit ghi tag vào `idp-gitops/golden/demo/values.yaml` (`73e2a6f`) | https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/51496722048 |
| `CI — workload-b` (build mới trước Lab 7) | **PASS** (`d65804d`, tag `af35719-4` kèm digest) | https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/51496744574 |

