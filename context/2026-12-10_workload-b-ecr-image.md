# Workload B dùng image tự build trong CI, push ECR (phương án 1a)

**Ngày:** 2026-12-10
**Thành phần:** infrastructure, gitops, other (CI, scripts)
**Loại:** config

## Mô tả
Buổi "điểm số đáng tin", phần 2 (`docs/plans/scoring-session-2-prompt.md`), branch `feat/sc-image-checks`.

**Vấn đề.** Job `experiment-images` (Trivy, DB 2026-12-10) thấy image B `nginx:1.30.9-alpine-slim` chính thức còn 0 Critical / 1 High (busybox CVE-2026-140044, sửa ở r32) / 1 Medium (zlib) có bản sửa.
- SC = 3/5 × 100 − 5 = 55, nên B = 86.15 (Good), dưới ngưỡng B ≥ 90 đã chốt.
- B cần SC ≥ 67.5, tức image không còn CVE High nào có bản sửa. Image upstream không đảm bảo điều này ổn định.

**Phương án người dùng chọn (1a):** tự build image B trong CI và push ECR.
- Đã loại: 1b dùng GHCR (không cần terraform, nhưng lệch luồng CI → ECR), 2 hạ ngưỡng B xuống ≥ 75, 3 kiểm image ngay trước lab.

**Thay đổi:**
- `idp-gitops/experiments/workload-b-excellent/image/Dockerfile`: `FROM nginx:1.30.9-alpine-slim@sha256:42e4bf30…` + `RUN apk upgrade --no-cache`, `USER 101`.
  - Argo CD (directory, recurse) chỉ đọc YAML/JSON, nên Dockerfile không bị coi là manifest.
  - `k8s-render-check.sh` chỉ gom `*.y*ml`.
- `.github/workflows/ci-workload-b.yml` (mới), trigger: push `main` khi đổi `image/**` hoặc chính workflow, `workflow_dispatch`, `workflow_call` (gọi từ `build-all`).
  1. `docker build --pull --no-cache`.
  2. Trivy JSON → bảng P2 trong summary.
  3. **Trivy gate `CRITICAL,HIGH` + `ignore-unfixed`, `exit-code 1`.**
  4. Push ECR `retail-store/workload-b-excellent:<sha7>-<run_number>`.
  5. `scripts/ci-set-image.sh` ghi `<registry>/…:<tag>@<digest>` vào `deployment.yaml`, rồi commit `[skip ci]` có retry như `_build-push.yml`.
  - Workflow tách riêng, không dùng `_build-push.yml`, vì hai lý do:
    - Gate khác: `_build-push` chỉ chặn CRITICAL, và cần ghim digest.
    - Sửa `_build-push.yml` sẽ kích hoạt lại CI của cả 7 service khi merge.
- `scripts/ci-set-image.sh`: case `workload-b-excellent` với tham số thứ 4 `digest` (bắt buộc `sha256:`).
  - Ghi bằng `sed`, giữ nguyên comment của manifest, kiểm có đúng một dòng `image:`.
  - Đã thử trên bản sao: thay đúng dòng 61; thiếu digest thì exit 1.
- `deployment.yaml` của B: `image: ECR_REGISTRY_NOT_SET/retail-store/workload-b-excellent:not-built` cho tới khi CI build.
  - Cùng quy ước với `compliance-engine`; `k8s-render-check.sh` bỏ qua `ECR_REGISTRY_NOT_SET` và `dkr.ecr`.
- `scripts/aws-up.sh` preflight: image B phải trỏ tới registry ECR của account và tag phải có trong ECR. Nếu không, preflight FAIL.
- `.github/workflows/validate.yml` job `experiment-images`:
  - Workload có `image/Dockerfile` (B) được build tại chỗ rồi mới quét, vì validate không có credential AWS để kéo image ECR.
  - Phần tóm tắt chuyển sang `scripts/trivy-p2-summary.sh` (mới), dùng chung với `ci-workload-b.yml`.
- `.github/workflows/build-all.yml`: thêm job `workload-b` gọi `ci-workload-b.yml`.
- `infrastructure/03-ecr/ecr.tf`: thêm `workload-b-excellent` vào `local.repositories`.
  - `04-oidc` đọc `repository_arns` qua remote state nên không phải sửa code (chỉ sửa comment), nhưng phải `apply` lại để policy push có ARN mới.
- `compliance-engine/README.md` (mục "Cách chấm điểm") và docstring `test_real_abc.py`:
  - Mô tả image tự build và lý do.
  - Gate CRITICAL/HIGH bảo đảm B ∈ {93.85, 100} tại thời điểm build (Kyverno 9/9 PASS; SC 80 hoặc 100).

## Các file đã thay đổi
- `infrastructure/03-ecr/ecr.tf`, `infrastructure/04-oidc/main.tf` (comment)
- `idp-gitops/experiments/workload-b-excellent/{deployment.yaml,image/Dockerfile}`
- `.github/workflows/{ci-workload-b.yml,validate.yml,build-all.yml}`
- `scripts/{ci-set-image.sh,trivy-p2-summary.sh,aws-up.sh}`
- `compliance-engine/README.md`, `compliance-engine/tests/test_scorer/test_real_abc.py`

## Kiểm chứng
- `python -m pytest tests/ -q`: 126 passed.
- `validate-local.sh` (WSL): yaml, placeholders, sh, terraform (cả `03-ecr`, `04-oidc`), pytest PASS.
  - tsc FAIL chỉ vì repo không có `backstage/node_modules`; lần này không sửa Backstage.
- CI `validate` run 48466660635 (commit `584db84`): xanh toàn bộ.
  - Job `experiment-images (workload-b-excellent)` build `image/Dockerfile` rồi quét.
  - `apk upgrade` nâng busybox r31 → r32 và zlib 1.3.2-r1 → 1.4-r0.
  - Trivy (DB 2026-12-10): **0 Critical / 0 High / 0 Medium** có bản sửa, không có mức nào khác. Theo P2, B = 100 nếu Kyverno giữ 9/9 PASS.
- `terraform plan` (đọc, không đổi tài nguyên, WSL, 2026-12-10 03:45 UTC):
  - `03-ecr`: 2 to add (`aws_ecr_repository.services["workload-b-excellent"]` + lifecycle policy), 0 change, 0 destroy.
  - `04-oidc`: no changes. Đúng dự kiến, vì remote state của 03-ecr chưa có repo mới; plan lại sau khi apply 03-ecr.
- **`terraform apply 03-ecr`** (người dùng đồng ý, 2026-12-10 03:54 UTC, WSL, `lib.sh` `tf_apply_or_plan`):
  - Kết quả: `Apply complete! Resources: 2 added, 0 changed, 0 destroyed.`
  - `aws ecr describe-repositories`: `retail-store/workload-b-excellent`, MUTABLE, scan on push.
- Plan `04-oidc` sau đó: `aws_iam_role_policy.ecr_push` update in-place, chỉ thêm ARN `repository/retail-store/workload-b-excellent` vào statement `ECRPushPullRetailStore` (0 add, 1 change, 0 destroy). 
- **`terraform apply 04-oidc`** (người dùng đồng ý, 2026-12-10 04:00 UTC):
  - Kết quả: `Apply complete! Resources: 0 added, 1 changed, 0 destroyed.`
  - `aws iam get-role-policy` xác nhận statement push/pull có đủ 8 repo, gồm `retail-store/workload-b-excellent`.
- PR #20 mở từ `feat/sc-image-checks`.

## Ghi chú / Vấn đề còn lại
- **Trình tự bắt buộc:**
  1. `terraform apply` `03-ecr`, rồi `04-oidc` (lớp nền, cần người dùng xác nhận plan).
  2. Merge PR: `ci-workload-b` chạy vì có đổi `image/**`, build, push và commit digest.
  3. `aws-up.sh`.
  - Merge trước khi apply thì `ci-workload-b` fail ở bước push, vì repo ECR chưa có. Chạy lại bằng `workflow_dispatch` sau khi apply.
- **Account id** sẽ xuất hiện trong `deployment.yaml` của B sau khi CI ghi digest. Nó đã có sẵn trong `apps/image-registry.yaml` và kustomization của engine, vì Argo CD cần URI ECR đầy đủ.
- **Image trôi theo thời gian:** CVE High công bố sau lúc build vẫn làm check High FAIL trên cluster. Chạy lại `ci-workload-b` ngay trước lab.
- Chưa kiểm Pod B Ready với image tự build (cùng base, chỉ khác `apk upgrade` và `USER 101`). Kiểm ở lab (audit 5.5).
