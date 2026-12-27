# Tiến độ: testable rebuild

**Ngày bắt đầu:** 2026-11-15
**Branch:** `feat/testable-rebuild`
**Plan gốc:** `docs/plans/testable-rebuild.md`

## Đang làm
- 2026-11-16: PR #1 đã merge vào `main` (d52d859). Buổi AWS làm trên branch `fix/aws-lab-1`. Đang chờ người dùng xác nhận account trước khi chạy `aws-foundation-up.sh --dry-run`.

## Checklist

### Theo dõi
- [x] Tạo branch, lưu prompt, tạo progress file

### Giai đoạn 0 — Terraform
- [x] Một backend bucket (partial backend config), key `03-ecr` (#2) — validate (WSL)
- [x] `00-bootstrap` tạo state bucket (state local, prevent_destroy) — validate (WSL)
- [x] Tách lớp nền (00, 03, 04 + SSM qua script) / lớp tạo-huỷ (01, 02, 05); tag `Layer` — validate (WSL)
- [x] Nối module bằng `terraform_remote_state` (02←01, 04←03, 05←01) (#3, #4) — validate (WSL); chưa plan với AWS
- [x] ECR `compliance-engine` (#9), `force_delete=false`, giữ 10 image — validate (WSL)
- [x] Biến cấu hình node; mặc định 2× t3.large ON_DEMAND, max 3, disk 30GB (#12) — validate (WSL)

### Giai đoạn 0 — GitOps
- [x] `repoURL`/path toàn bộ Application (#1, #7), sync-wave + health Application — YAML parse (máy); render/kubeconform ở CI
- [x] Autoscaler region + SA do Terraform tạo kèm role ARN (#8)
- [x] Image compliance-engine qua kustomize images (#19); Secret bỏ khỏi Git, key do script tạo (#17)
- [x] `ui` ClusterIP (LB duy nhất: internal LB compliance-engine cho Backstage)
- [x] Catalog `argocd/app-name: retail-store-*` (#11, #25)
- [x] PostgreSQL riêng trong namespace compliance (#18)
- [x] Argo CD chỉ cài bằng Terraform + argocd-apps root (#5); xoá bootstrap.sh/.ps1 (#6)

### Giai đoạn 0 — CI
- [x] Workflow về root `.github/workflows`, path filter, `GITOPS_TOKEN` (tuỳ chọn) + `AWS_ROLE_ARN` (#1, #10) — chưa chạy CI

### Giai đoạn 0 — Compliance engine
- [x] build-backend (#13) — `pip install -e .[dev]` chạy được trên py3.12 (máy)
- [x] Bỏ `await` load_incluster_config — test hồi quy fail trên code cũ, pass trên code mới (máy)
- [x] Sửa test_engine.py, test_normalize_all_returns_only_valid (máy: pytest pass)
- [x] Migration từ DB trắng (#14) — chọn `create_all`, bỏ Alembic (chưa kiểm chứng trên PostgreSQL thật; kiểm ở engine-smoke CI)
- [x] POST /scans có body (#15) — API nhận `{}`/rỗng; script/tài liệu gửi `{}` (SETUP viết lại ở GĐ4)
- [x] Parser kube-bench kiểm kiểu (máy: test dict/list)
- [x] Trivy dedup key / finding ID (máy: test)

### Giai đoạn 0 — Backstage
- [x] Port/URL 7007 (#23)
- [x] Proxy → `${COMPLIANCE_ENGINE_URL}/api/v1` qua internal LB (#24) — chưa kiểm chứng trên AWS
- [x] Đăng ký template trong catalog (#26)
- [x] API contract 5.1 (adapters.ts) + empty state — tsc pass; contract-check với response dựng từ model backend pass (máy); với API thật ở engine-smoke CI

### Giai đoạn 1
- [x] `.github/workflows/validate.yml` — **CI PASS 14/14** ở run 43715994569 (vòng 5)
- [x] `scripts/validate-local.sh` pass trên máy: placeholders, yaml, sh, terraform (WSL), pytest 68 passed, tsc — tổng 32s

### Giai đoạn 2
- [x] Collector fixture mode (`COLLECTOR_MODE=fixtures`, fixtures/scenario-abc) (máy: test)
- [x] Job `engine-smoke` + `contract-check.mjs` — PASS trong CI (scan=1, 34 findings, score 35.31 poor cho toàn bộ fixture A+B+C; rule WS-004; contract-check OK)

### Giai đoạn 3
- [x] `aws-foundation-up.sh`, `aws-up.sh`, `aws-down.sh`, `smoke.sh` (có `--dry-run`) — bash -n + dry-run không credential (máy); chưa chạy với AWS
- [x] Tool trong WSL (2026-11-16, `scripts/wsl-tools.sh`): terraform 1.11.4, tflint 0.53.0, kubectl v1.35.0 (sha256 OK), aws-cli 2.22.0 ở `~/tools/bin`; PATH thêm vào `~/.bashrc`. AWS profile `idp` (us-east-1) do người dùng cấu hình trong WSL; STS 2026-11-16: account <account-id>, `arn:aws:iam::<account-id>:user/idp`.
- [x] Lớp nền trên AWS (2026-11-16, `aws-foundation-up.sh`, 174s) — kiểm bằng `aws iam get-role`, `ecr describe-repositories`, `s3 ls`, `ssm get-parameters-by-path`
- [~] Chạy thật trên EKS (2026-11-16, lần 1): hạ tầng dựng/huỷ OK (up ~21 phút tới secret, down 32 phút); Argo CD chưa all Healthy, chưa chạy smoke — xem `context/2026-11-16_aws-lab-1-eks-first-run.md`
- [ ] Smoke pass trên EKS (chờ xác nhận: push branch → CI; merge main; dùng credential AWS)

### Giai đoạn 4
- [x] Viết lại `docs/SETUP.md` (troubleshooting mới có lỗi local; bổ sung lỗi AWS sau lần chạy đầu)

## Quyết định đã chốt
(Xem `docs/plans/testable-rebuild.md` mục "Quyết định đã chốt"; quyết định bổ sung ghi dưới đây.)

- **Tool local** (2026-11-15, được đồng ý): terraform 1.11.4 (`use_lockfile` của S3 backend cần ≥1.10), tflint 0.53.0, node 20.18.0, gh 2.62.0, aws-cli 2.22.0 (giải nén MSI) trong `C:/tools/*`. Python 3.12.10 có sẵn ở `C:/tools/python`. PATH (Git Bash): `/c/tools/terraform:/c/tools/tflint:/c/tools/node:/c/tools/gh/bin:/c/tools/awscli/Amazon/AWSCLIV2`.
- **Schema DB**: dùng `Base.metadata.create_all` lúc startup, bỏ Alembic. Lý do: migration duy nhất tham chiếu bảng `scans` chưa tồn tại, startup đã dùng create_all; một cơ chế idempotent là đủ cho khóa luận. Đổi schema sau này thì cần thêm Alembic lại có baseline.
- **Compose local**: mặc định fixture mode, không mount kubeconfig (image không có AWS CLI cho EKS exec credential, #16).
- **Terraform trên Windows**: Application Control chặn `terraform-provider-*.exe`. Người dùng chọn chạy `terraform validate`/`tflint` trong WSL Ubuntu-22.04 (`~/tools/bin`: terraform 1.11.4, tflint 0.53.0). `scripts/terraform-validate.sh` dùng chung cho WSL và CI.
- **Backend**: một bucket `idp-tfstate-<account>-us-east-1` (tên mặc định của 00-bootstrap), truyền qua `-backend-config=bucket=...` và `TF_VAR_state_bucket` — không ghi cứng account ID.
- **SSM**: secret do script `aws ssm put-parameter` nạp (SecureString, prefix `/idp`), không quản lý bằng Terraform để giá trị không nằm trong state.
- **Image registry/tag**: account ID chỉ xuất hiện ở 2 file "MANAGED BY CI" (`idp-gitops/apps/image-registry.yaml`, `idp-gitops/compliance/compliance-engine/kustomization.yaml`), do `scripts/ci-set-image.sh` ghi. Giá trị khởi đầu `ECR_REGISTRY_NOT_SET` / `not-built`; aws-up preflight phải dừng nếu chưa chạy `build-all`.
- **Secret vào cluster**: script `kubectl create secret` từ SSM (không dùng External Secrets Operator). Lý do: không thêm operator/CRD/IRSA, ít thành phần hỏng hơn cho lab tạo-huỷ; Argo CD không quản lý các Secret này nên không ghi đè. Secret demo của catalog-mysql/orders-postgres cũng chuyển ra khỏi Git.
- **Đường Backstage EC2 → engine**: Service `compliance-engine-internal` type LoadBalancer internal (Classic ELB của legacy cloud provider, không cần AWS LB Controller). Đây là LB duy nhất; aws-down xoá trước khi destroy VPC.
- **Backstage EC2 mặc định không dựng trong aws-up** (cần `--with-backstage`): repo chưa có `packages/app`, `packages/backend` (audit #22) nên image Backstage chưa build được.
- **kubectl/helm**: không cài trên Windows. Script AWS chạy trong AWS CloudShell hoặc Linux; nếu có Docker thì gọi kubectl qua image.
- **kubectl cho buổi AWS** (2026-11-15, người dùng chốt): cài kubectl v1.35.0 vào `~/tools/bin` trong WSL Ubuntu-22.04 (không cài trên Windows); script AWS chạy trong WSL với `AWS_PROFILE=idp`.
- **Line endings**: `.gitattributes` ép LF (trừ `.ps1`) để script chạy được trên Linux/CI.

## Lỗi đang dở
(không có)

## Kết quả CI (2026-11-15, branch feat/testable-rebuild)
| Vòng | Run | Kết quả | Lỗi tìm được → sửa |
|---|---|---|---|
| 1 | 43714705374 | 10/14 | `import app.models` ghi đè `app` trong lifespan (API không start); `disallow-latest-tag` dùng foreach nên không autogen; overlay `environments/dev` rỗng; `actions/cache@v4.1.2` bị chặn |
| 2 | 43715177717 | 13/14 | nối manifest không có newline (lỗi script) |
| 3 | 43715401370 | 13/14 | values Kyverno `crds.groups.*: true` sai kiểu → chart không render (lỗi thật, sẽ chặn Argo CD) |
| 4 | 43715681311 | 13/14 | kubeconform -strict từ chối RoleBinding của chính chart kyverno → chỉ strict cho manifest repo |
| 5 | 43715994569 | **14/14** | — repo 88/88 hợp lệ; upstream 277 hợp lệ, 18 bỏ qua (thiếu schema CRD); 12 image bên thứ ba tồn tại; 9 chart version tồn tại |


## Bước tiếp theo
0. Buổi sau bắt đầu bằng prompt `docs/plans/aws-session-prompt.md`.
1. Người dùng review và merge PR vào `main` (hỏi trước khi merge; không tự merge). Sau merge, kiểm CI trên `main` xanh.
2. Khi được đồng ý dùng credential AWS: trong CloudShell `bash scripts/cloudshell-tools.sh`, rồi `bash scripts/aws-foundation-up.sh --dry-run` → chạy thật → đặt GitHub secret `AWS_ROLE_ARN` (+ Workflow permissions Read and write) → chạy workflow `build-all` trên `main`.
3. `bash scripts/aws-up.sh --dry-run` → aws-up → smoke → sửa lỗi → **luôn** `aws-down`; ghi tiến độ vào file này trước mỗi lệnh tốn tiền.
4. Chưa kiểm chứng (sẽ thấy ở bước 3): chart 2024 trên K8s 1.35, internal CLB, `kube-bench v0.8.0 --benchmark eks-1.2.0`, image `cluster-autoscaler v1.35.0`, đủ tài nguyên 2× t3.large.

## CI trên main sau merge (2026-11-16)
| Workflow | Run | Kết quả | Nguyên nhân |
|---|---|---|---|
| validate | 43791263227 | pass | — |
| CI — ui/cart/catalog/orders/checkout/compliance-engine | 43791263217 … 43791263366 | fail ở "Set up job" (4–8s) | `aquasecurity/trivy-action@0.28.0` không resolve được (không phải lỗi thiếu `AWS_ROLE_ARN` như dự đoán). Chặn `build-all`; cần sửa ref action trong `_build-push.yml` trước khi chạy build-all. |

Ghi chú: commit `wsl-tools.sh` (e886670) không vào được PR #1 (push sau khi merge) → cherry-pick sang `fix/aws-lab-1`.

## Nhật ký lệnh AWS (buổi 2026-11-16)
| Thời điểm (UTC) | Lệnh | Tạo gì | Chi phí ước tính | Kết quả |
|---|---|---|---|---|
| 2026-11-16 02:46 | `aws-foundation-up.sh --dry-run` (WSL, AWS_PROFILE=idp) | không | 0 | exit 0; 00-bootstrap plan 5 add/0/0; 03/04 chưa plan được (chưa có bucket); SSM would put 5 |
| 2026-11-16 02:50 | `aws-foundation-up.sh --yes` (người dùng chọn chạy full) | S3 state bucket, 6 ECR repo, GitHub OIDC provider + IAM role CI, 5 SSM SecureString | < $0.01/tháng (S3) + ECR $0.10/GB-tháng khi có image; OIDC/IAM/SSM $0 | **exit 0, 174s**: 00-bootstrap 5 add, 03-ecr 12 add, 04-oidc 3 add; SSM put 5 (generated) |

## Output lớp nền (2026-11-16, không chứa secret)
- State bucket: `idp-tfstate-<account-id>-us-east-1` (state 03-ecr, 04-oidc trong bucket; state 00-bootstrap **chỉ ở local** `infrastructure/00-bootstrap/terraform.tfstate`, git ignore — mất file thì script tự import lại)
- ECR registry: `<account-id>.dkr.ecr.us-east-1.amazonaws.com` — 6 repo `retail-store/{ui,cart,catalog,orders,checkout,compliance-engine}`, MUTABLE
- CI role ARN: `arn:aws:iam::<account-id>:role/github-actions-idp-compliance-scorecard`; trust: OIDC `token.actions.githubusercontent.com`, aud `sts.amazonaws.com`, sub `repo:tranduyloc895/idp-compliance-scorecard:*` (mọi branch/PR của repo)
- SSM `/idp/...`: 5 SecureString tự sinh (postgres-password, catalog-db-password, catalog-db-root-password, orders-db-password, grafana-admin-password); chưa có gemini-api-key, telegram-bot-token

## Bước tiếp theo (cập nhật 2026-11-16)
1. [x] Sửa ref trivy-action → SHA v0.36.0 (commit b058f7b), PR `fix/aws-lab-1` → main.
2. [x] 2026-11-16 03:17 UTC: `gh secret set AWS_ROLE_ARN` (người dùng đồng ý) = role ARN CI. Workflow permissions mặc định của repo = `read`, **không cần đổi**: `_build-push.yml`/`build-all.yml`/`ci-*.yml` khai báo `permissions: contents: write, id-token: write, security-events: write` ở cấp workflow (repo cá nhân, không có giới hạn org). `main` không có branch protection/ruleset nên `GITHUB_TOKEN` push được commit tag.
3. Merge fix vào main (hỏi), rồi chạy `build-all` trên main (hỏi).

## CI build trên main sau merge PR #2 (2026-11-16 03:20 UTC)
- Merge PR #2 tự kích hoạt 6 workflow `CI — *` (path filter có `_build-push.yml`); người dùng đồng ý cho chạy thay `build-all`.
- Kết quả: cả 6 qua *Set up job* (fix trivy-action OK) nhưng fail ở `Configure AWS credentials (OIDC)`: `Not authorized to perform sts:AssumeRoleWithWebIdentity`. Không có image nào lên ECR, không có commit nào của CI vào main.
- Nguyên nhân: repo bật **immutable subject** (`use_immutable_subject: true`), `sub` = `repo:tranduyloc895@141894428/idp-compliance-scorecard@1405539355:...`; trust policy chỉ có `repo:tranduyloc895/idp-compliance-scorecard:*`.
- Sửa (branch `fix/aws-lab-2`): `04-oidc` thêm `github_owner_id`/`github_repo_id`, `sub` StringLike nhận cả hai dạng. `terraform plan 04-oidc`: 0 add, 1 change (assume_role_policy), 0 destroy. validate-local PASS.

## Bước tiếp theo (cập nhật 2026-11-16 03:25)
1. 2026-11-16 03:27 UTC: người dùng đồng ý → `terraform apply 04-oidc` (WSL, AWS_PROFILE=idp; chỉ đổi assume_role_policy, $0) — **xong**: 0 add, 1 change, 0 destroy; `aws iam get-role` xác nhận sub có cả hai dạng.
2. 2026-11-16 03:29 UTC: người dùng đồng ý → `gh workflow run build-all --ref main` (6 image → Trivy gate → push ECR → CI commit tag vào main). Chi phí: ECR ~$0.10/GB-tháng (ước tính 1–2 GB) + phút GitHub Actions (repo public, miễn phí) — **xong, run 43798460094: 1/6 pass**.
3. Merge PR `fix/aws-lab-2` (hỏi).

## Kết quả build-all lần 1 (run 43798460094, 2026-11-16 03:26–03:31 UTC)
- OIDC/ECR login OK cho cả 6 (fix 04-oidc có hiệu lực).
- `compliance-engine`: pass Trivy gate → push `retail-store/compliance-engine:f71fced` (~98 MB) → CI commit `98dff48` vào main (kustomization.yaml).
- 5 service Retail Store **bị Trivy gate chặn** (CRITICAL có bản sửa; Trivy v0.70.0 qua trivy-action v0.36.0). Không push, không commit tag:
  | Service | CRITICAL | Gói chính (cài → bản sửa) |
  |---|---|---|
  | ui (Java, Boot 3.5.5) | 9 | netty-handler 4.1.124 → 4.1.137; spring-webflux 6.2.10 → **chỉ có 7.0.9**; thymeleaf(+spring6) 3.1.3 → 3.1.5 |
  | cart (Java, Boot 3.5.5) | 10 | netty-handler; tomcat-embed-core 10.1.44 → 10.1.58; spring-webmvc 6.2.10 → **chỉ có 7.0.9** |
  | orders (Java, Boot 3.5.5) | 10 | như cart |
  | catalog (Go) | 1 | google.golang.org/grpc v1.73.0 (indirect) → 1.79.3 |
  | checkout (Node) | 6 | form-data 2.3.3, protobufjs 7.4.0, proxy-addr 2.0.7, tar 7.5.7 (+2) |
- CVE của Spring Framework chỉ có bản sửa ở 7.0.x → cần Spring Boot 4 (đổi major). Chờ người dùng chọn hướng xử lý.
- **Quyết định (2026-11-16, người dùng chọn):** Trivy gate **report-only** cho 5 service Retail Store (`trivy_gate: false` trong `ci-{ui,cart,catalog,orders,checkout}.yml` và matrix `build-all`); `compliance-engine` và template Golden Path vẫn gate. Lý do: code mẫu upstream, CVE Spring 6.2 chỉ sửa ở 7.x (cần Spring Boot 4, ngoài phạm vi); CVE còn lại thành dữ liệu thật cho miền Supply Chain qua Trivy Operator. SARIF vẫn upload.

## Bước tiếp theo (cập nhật 2026-11-16)
1. PR `fix/aws-lab-2` → main (OIDC immutable subject + Trivy report-only). Hỏi trước khi merge. Lưu ý: merge sửa `_build-push.yml` nên **tự kích hoạt 6 workflow `CI — *`** trên main (tương đương build-all) → theo dõi tới khi 6 image lên ECR và tag được commit.
2. Kiểm `image-registry.yaml` + tag 5 service trong main; `aws-up.sh --dry-run`.

## Merge PR #3 → 6 workflow CI trên main (2026-11-16 03:36–03:50 UTC)
- PR #3 merge `f474fb2` (validate xanh trước khi merge). Tự kích hoạt 6 `CI — *`.
- Build → Trivy → push: **6/6 pass** (Retail Store report-only, compliance-engine pass gate).
- Update GitOps: chỉ ui push được; 5 job còn lại bị `remote: Permission to ... denied to github-actions[bot]` (403) ở **cả lần push đầu**, kể cả compliance-engine (03:41:52, trước khi ui push lúc 03:42:07, push fast-forward). Quyền token giống hệt nhau (Contents: write). Không xác định được nguyên nhân từ log; `gh run rerun --failed` lần lượt từng job → cả 5 push thành công (retry/rebase hoạt động). Coi là lỗi tạm thời phía GitHub; theo dõi nếu lặp lại (giải pháp dự phòng: `GITOPS_TOKEN` là PAT fine-grained, hoặc gộp commit tag vào một job).
- main hiện tại: `5fa651c`. `image-registry.yaml` = `<account-id>.dkr.ecr.us-east-1.amazonaws.com`; tag cả 6 service = `f474fb2`.
- ECR (tag `f474fb2`): ui 168 MB, cart 235 MB, catalog 67 MB, orders 409 MB, checkout 162 MB, compliance-engine 98 MB (+ `f71fced` 98 MB) ≈ 1.2 GB ≈ $0.12/tháng.

## Bước tiếp theo (cập nhật 2026-11-16 03:52)
1. [x] `aws-up.sh --dry-run` (03:55 UTC): exit 0; preflight pass (6 image f474fb2); 01-network plan 19 add/0/0; 02 chưa plan được. Evidence `docs/evidence/aws/20261116T035455Z-up/`.
2. **2026-11-16 04:00 UTC: người dùng đồng ý → `aws-up.sh --yes`** (WSL, AWS_PROFILE=idp). Tạo: VPC + NAT/EIP, EKS 1.35 + 2× t3.large, KMS, CloudWatch Logs, Argo CD + root app; sau sync: internal CLB + ~111 GB EBS. **Bắt đầu tính tiền ≈ $0.35/giờ** cho tới `aws-down.sh`. — hạ tầng xong (network 143s, EKS ~17m, secret 65s); Argo CD kẹt (chart cũ); người dùng dừng lúc ~04:32 UTC. Chi tiết: `context/2026-11-16_aws-lab-1-eks-first-run.md`.

## Bước tiếp theo (cập nhật 2026-11-16 04:35)
1. [x] `aws-down.sh --yes` (04:40–05:12 UTC, 1923s, exit 0): 02 46 destroyed, 01 19 destroyed, không tài nguyên mồ côi (kiểm thêm bằng CLI). Lớp nền còn nguyên. Chi phí buổi ước tính < $1.
2. Buổi sau: nâng Argo CD lên 3.x; Kyverno chart mới hoặc override image `bitnami/kubectl`; xử lý thiếu CPU request + autoscaler không scale; rà version trivy-operator/kps/loki; rồi `aws-up` → smoke. Xem `context/2026-11-16_aws-lab-1-eks-first-run.md` mục "Lỗi tìm được".

## 2026-11-30 — branch `fix/aws-lab-4`
- [x] Nâng chart platform cho K8s 1.35 (Argo CD 10.11.7/v3.5.7, Kyverno 3.9.2, trivy-operator 0.38.1, kps 93.3.0, loki 7.6.0, promtail 6.17.1, metrics-server 3.14.0, cluster-autoscaler 9.59.0); kubeconform 1.35; kyverno CLI 1.19.2; CI kiểm image cả chart upstream — CI 14/14 pass (run 46341450394). Chi tiết `context/2026-11-30_chart-upgrades-k8s-1-35.md`.
- [x] CPU request cỡ lab (5,1 → 2,96 core / 3,86 = 77%, CI kiểm budget 85%) + diagnostics cho autoscaler (nguyên nhân CA chưa xác định chắc; chart 9.59.0 có thể đã sửa). `context/2026-11-30_lab-sizing-cpu-autoscaler.md`
- [x] Internal CLB: **đã được tạo** ở lab 1 (đọc nhầm evidence) — EKS→CLB kiểm chứng trên AWS; Backstage→CLB chưa kiểm
- [x] `aws-down.sh`: xoá child trước root (root timeout 120s); kiểm mồ côi trước destroy chỉ xét tài nguyên k8s; `tf_output` không nhận khung cảnh báo — dry-run với AWS pass. `context/2026-11-30_aws-down-order-clb-correction.md`
- [x] PR #5 → main (`3257e13`, 2026-11-30): rà diff + quét secret, CI 26/26, validate trên main 13/13; merge chỉ chạy `validate` (không build).
- [ ] aws-up lần 2 → smoke → aws-down (xem bước tiếp theo)

## Bước tiếp theo (cập nhật 2026-11-30)
Buổi sau bắt đầu bằng prompt `docs/plans/aws-session-2-prompt.md` (mục tiêu: hoàn tất hệ thống).
1. Hỏi người dùng phạm vi: có gồm Backstage (#22) không (đề xuất: không, làm buổi riêng).
2. Giai đoạn A (offline): audit 5.2 (missing data ≠ 100) + 5.3 (điểm riêng A/B/C, tách điểm hạ tầng) trong compliance-engine, fixture, engine-smoke, contract, `smoke.sh` → PR → merge (tự build image compliance-engine).
3. Giai đoạn B: `aws-up` lần 2 (Argo CD 3.5, chart mới, CPU cỡ lab) → `smoke.sh` PASS → vòng E2E sửa workload A → scan lại.
4. Giai đoạn C: `aws-down`, evidence, SETUP/progress/context.

## 2026-12-02 — buổi lab 2 (hoàn tất hệ thống)
- **Phạm vi (người dùng chốt 2026-12-02):** không gồm Backstage (#22) — làm giai đoạn A–C; Backstage để buổi riêng. Ngoài phạm vi: 5.4, #27, #22.
- [x] Giai đoạn A (offline, branch `fix/score-semantics`): audit 5.2 + 5.3, fixture A/B/C, engine-smoke, contract-check, `adapters.ts`, `smoke.sh` → PR → merge (hỏi)
  - [x] Code + test (máy): pytest 104 passed, tsc OK, contract-check (response dựng từ pipeline) OK, đoạn score của smoke.sh với api giả 8/8, validate-local 6/6 — chi tiết `context/2026-12-02_score-semantics-5-2-5-3.md`
  - [x] CI validate 14/14 trên branch (run 46790085054). engine-smoke với PostgreSQL thật: scan cluster valid, `/scores` vẫn trả scan cluster sau scan namespace, A=0.0 < C=34.49 < B=100.0 (fixture), hạ tầng 55.0
  - [x] PR #7 merge `e3d6445` (2026-12-02, người dùng đồng ý) → `CI — compliance-engine` run 46790929341 pass (Trivy gate, push ECR, update GitOps không bị 403) → main `dfd0ef3`: `newTag: e3d6445`. Branch đã xoá local + remote.

## Bước tiếp theo (cập nhật 2026-12-02)
1. Giai đoạn B: `aws sts get-caller-identity` (WSL, `AWS_PROFILE=idp`) → người dùng xác nhận account → `aws-up.sh --dry-run` → tóm tắt → hỏi → ghi nhật ký lệnh AWS vào file này + commit → `aws-up.sh --yes` (≈ $0.35/giờ).
2. Image: compliance-engine `e3d6445` (5.2/5.3), 5 service Retail Store `f474fb2`.

## Nhật ký lệnh AWS (buổi 2026-12-02)
| Thời điểm (UTC) | Lệnh | Tạo gì | Chi phí ước tính | Kết quả |
|---|---|---|---|---|
| 2026-12-02 ~01:57 | `aws sts get-caller-identity` (WSL, AWS_PROFILE=idp) | không | 0 | account <account-id>, `arn:aws:iam::<account-id>:user/idp` — người dùng xác nhận |
| 2026-12-02 01:58 | `aws-up.sh --dry-run` | không | 0 | exit 1: preflight pass (6 image, engine `e3d6445`); 01-network plan 19 add/0/0; 02-cluster-eks plan lỗi `Unsupported attribute vpc_id` — **bug dry-run**: state 01 rỗng (sau aws-down) vẫn tồn tại trong S3, `state_exists` chỉ kiểm object → cố plan 02. Không ảnh hưởng chạy thật (01 apply trước). Sửa ở giai đoạn C. Evidence `docs/evidence/aws/20261202T015843Z-up/` |
| **2026-12-02 02:03** | **`aws-up.sh --yes`** (người dùng đồng ý; chạy nền trong WSL) | VPC + NAT/EIP, EKS 1.35 + 2× t3.large, KMS, CloudWatch Logs, Argo CD + root app; sau sync: internal CLB + ~111 GB EBS | **≈ $0.35/giờ** tới khi `aws-down.sh` | exit 1 lúc 03:05 (timeout chờ Argo CD): network 19 add (~3m), EKS 46 add (~17m), secret 5, 22 app — 21 Synced/Healthy, `platform-kyverno` OutOfSync/Healthy. Evidence `20261202T020328Z-up/` |
| 2026-12-02 02:36–03:19 | PR #8 (`d3be6dc`), PR #9 (`1a84592`) — người dùng đồng ý merge | không (GitOps) | 0 | `root` hết OutOfSync (finalizer); Kyverno CRD có label thật nhưng app vẫn OutOfSync |
| 2026-12-02 03:07 | `smoke.sh` | kube-bench job, scan 3 | 0 | exit 1: chỉ FAIL "mọi app Synced"; còn lại PASS — scan 3 valid, A=4.62 < C=34.49 < B=69.23. Evidence `20261202T030757Z-smoke/` |
| 2026-12-02 03:37 | `aws-down.sh --yes` (người dùng chọn phương án 3: huỷ, sửa Kyverno offline) | xoá lớp tạo-huỷ | dừng tính tiền | **exit 0, 1106s**: app 2,5m (root 5s), LB/PV 0, destroy 02 46 (~13,5m), 01 19 (~1,5m), không mồ côi; CLI xác nhận sạch, lớp nền còn. Tổng tính tiền ~111 phút ≈ $0.65. Evidence `20261202T033716Z-down/` |
| 2026-12-02 03:56 | `aws-up.sh --dry-run` trên branch PR #10 | không | 0 | exit 0: 01 plan 19 add, bỏ qua 02 có cảnh báo (state rỗng) |
- [~] Giai đoạn B: `aws-up` lần 2 (hạ tầng + 22 app, 21 Synced) → smoke: mọi check PASS trừ "mọi app Synced" (Kyverno OutOfSync) → điểm thật A=4.62 < C=34.49 < B=69.23 (scan 3 valid). **Vòng E2E (DoD 5) chưa làm** — người dùng chọn aws-down để sửa Kyverno offline. Chi tiết `context/2026-12-02_aws-lab-2-eks-smoke.md`
- [x] Giai đoạn C: `aws-down` OK (1106s, không mồ côi), evidence, SETUP (Troubleshooting/thời gian/chi phí), context log

## Bước tiếp theo (cập nhật 2026-12-02 03:58)
0. Buổi sau bắt đầu bằng prompt `docs/plans/aws-session-3-prompt.md` (Argo CD sạch + vòng E2E sửa workload A).
1. [x] PR #10 merge `24dcbcf` (2026-12-02, người dùng đồng ý; CI 14/14) — dry-run `state_has_resources`. Branch đã xoá.
2. Sửa Kyverno OutOfSync offline: thử annotation `argocd.argoproj.io/compare-options: ServerSideDiff=true` trên `platform-kyverno` (hoặc bỏ SSA cho CRD). Dữ liệu `docs/evidence/aws/20261202T033500Z-snapshot/`. Không kiểm được bằng CI (cần Argo CD thật) → kiểm ở buổi lab sau ngay sau aws-up.
3. Buổi lab sau: aws-up → Kyverno Synced → smoke PASS trọn → vòng E2E sửa workload A (DoD 5): rule recommendation → commit sửa `idp-gitops/experiments/workload-a-poor` → Argo CD sync → scan lại → điểm A tăng, finding biến mất (ID ổn định theo workload).
4. Tuỳ chọn: trivy `ClientServer` (lỗi lock cache ở pod nhiều container).

## 2026-12-04 — buổi lab 3 (Argo CD sạch + vòng E2E sửa workload A)
- Prompt: `docs/plans/aws-session-3-prompt.md`. Bắt đầu từ `main` = `6729253`, không PR mở, CI main xanh.
- **Phạm vi (người dùng chốt 2026-12-04):**
  - Kyverno vẫn OutOfSync sau bản sửa `ServerSideDiff` → timebox 30 phút trên cluster, rồi **ghi lỗi đã biết và làm tiếp vòng E2E** (DoD 3 ghi "chưa đạt: 1 app OutOfSync/Healthy").
  - **Không** gồm trivy `ClientServer`.
  - Finding sửa ở vòng E2E: `KYV-disallow-privilege-escalation-b6bb7733` (HIGH, WS) → `allowPrivilegeEscalation: false`. Dự kiến theo công thức scorer: WS của A 0 → 15 (pass 1/4 = 25, trừ 2 HIGH × 5), điểm A 4.62 → ≈ 12.69. Đây là số dự kiến, không phải kết quả đo.
  - Recommendation lấy trực tiếp theo ID này. `smoke.sh` lấy finding FAIL đầu tiên của A (lab 2: `require-run-as-non-root`, không sửa được vì nginx chạy root).
- [~] Giai đoạn A (offline): branch `fix/kyverno-server-side-diff` (CI → hỏi merge trước aws-up); branch `exp/e2e-fix-workload-a` (CI, chưa merge)
  - **Kyverno: tìm ra nguyên nhân mới offline.**
    - 11 CRD OutOfSync ở lab 2 là **đúng** 11 CRD mà subchart `kyverno-api` render với `annotations: {}`. Nguồn: artifact `rendered-manifests` của CI run 46810604679. Các CRD còn lại của chart không có map rỗng nào và đều Synced.
    - CRD live có managedFields `f:annotations: {}` thuộc `argocd-controller`, trong khi API server đã bỏ map rỗng. PR #9 mới sửa cùng kiểu lỗi này cho `labels`.
    - Docs Argo CD (diff-strategies): từ 3.1, Server-Side Diff được **tự dùng** cho app có `ServerSideApply=true`. Annotation `ServerSideDiff=true` vì vậy chỉ ghi tường minh, một mình nó không sửa được lỗi.
  - PR #11 (`c337cda`) gồm:
    - `kyverno-api.annotations` có giá trị thật; giữ `labels` của PR #9.
    - Annotation `ServerSideDiff=true`; ghi phương án dự phòng `Replace=true`, chưa áp.
    - Check mới trong `k8s-render-check.sh`: không CRD Kyverno nào được render ra map rỗng. Thử offline: bắt đúng 11 CRD trên bản render cũ, pass trên bản đã sửa.
  - PR #12 (draft, `b802c31`): A thêm `allowPrivilegeEscalation: false`; kỳ vọng `kyverno test` của A với policy này thành `pass`. **Chưa merge.**
  - `validate-local.sh placeholders yaml sh`: PASS.
  - CI xanh cả hai PR:
    - #11 run 47267726501: `rendered-manifests` có 0 map rỗng và 11 CRD mang `idp-platform/managed-by`; check mới pass.
    - #12 run 47267850669: `kyverno test` 27/27; A `disallow-privilege-escalation` = Pass.
  - **PR #11 merge `ea94044`** (2026-12-04, người dùng đồng ý). Branch đã xoá. PR #12 vẫn draft.

## Nhật ký lệnh AWS (buổi 2026-12-04)
| Thời điểm (UTC) | Lệnh | Tạo gì | Chi phí ước tính | Kết quả |
|---|---|---|---|---|
| 2026-12-04 04:45 | `aws sts get-caller-identity` (WSL, AWS_PROFILE=idp) | không | 0 | account <account-id>, `arn:aws:iam::<account-id>:user/idp`. Người dùng xác nhận |
| 2026-12-04 04:46 | `aws-up.sh --dry-run` (main `ea94044`) | không | 0 | **exit 0**. Preflight pass (47s; 5 service `f474fb2`, engine `e3d6445` có trong ECR). 01-network plan 19 add/0/0. Bỏ qua 02 kèm cảnh báo (state 01 rỗng), đúng như PR #10. Evidence `docs/evidence/aws/20261204T044632Z-up/` |
| **2026-12-04 ~04:55** | **`aws-up.sh --yes`** (người dùng đồng ý; chạy nền trong WSL; main `40b6819`, có PR #11) | VPC + NAT/EIP, EKS 1.35 + 2× t3.large, KMS, CloudWatch Logs, Argo CD + root app; sau sync: internal CLB + ~111 GB EBS | **≈ $0.35/giờ** tới khi `aws-down.sh` | **exit 0 lúc 05:39:45** (04:49:58 → 05:39:45, 49,8 phút gồm cả smoke).<br>Các bước: preflight 27s; network 19 add (579s); EKS 46 add (tới 1566s); secret 5 (tới 1619s); **22/22 app Synced/Healthy lúc 05:24:35** (tới 2075s, Kyverno Synced từ 05:21:36); SSM URL internal CLB; report đủ sau 858s tính từ đầu smoke (trivy xếp hàng); `smoke.sh` **PASS 15/15**.<br>Evidence `20261204T045000Z-up/` |
| 2026-12-04 05:39 | (trong aws-up) `smoke.sh`: **scan 2 = scan "trước"** | kube-bench job | 0 | scan 2 `valid=true`, 05:39:02. A=8.72 / C=34.49 / B=69.23, hạ tầng 28.75. A có Kyverno 9, Trivy 1 (lab 2: 3 CVE; `nginx:latest` đã đổi digest → SC 28.33). |
| 2026-12-04 05:41 | `GET /findings/2800/recommendation` (= `KYV-disallow-privilege-escalation-b6bb7733`, scan 2) | không | 0 | rule `WS-002`, CIS 5.2.5. Route nhận **id DB**, không nhận `finding_id`. Template gộp thêm `runAsNonRoot`/`runAsUser: 1000`, không áp được cho `nginx:latest`; PR #12 chỉ áp dòng "Main fix". Evidence `20261204T054500Z-e2e/` |
| 2026-12-04 06:04–06:08 | PR #12 merge `3f5f462` (người dùng đồng ý) → Argo CD sync → `smoke.sh` (**scan 4**) | kube-bench job | 0 | Pod A mới Ready lúc 06:05:12, digest không đổi. PolicyReport của Deployment, RS mới và Pod đều `pass`. **Scan 4: finding vẫn `fail`, A=8.72 không đổi.** Nguyên nhân: report `fail` của **ReplicaSet cũ** `857d7669b6` (0 replica) + `merge_duplicates` giữ kết quả xấu nhất. Sửa ở PR #13 (`fix/aws-lab-3-stale-replicaset`, pytest 107 passed). Evidence `20261204T054500Z-e2e/`, `20261204T060710Z-smoke/` |
| 2026-12-04 06:14–06:20 | PR #13 merge `28d3a8a` (người dùng đồng ý) → CI build/push engine `28d3a8a` → GitOps `8529795` → Argo CD → `smoke.sh` (**scan 5**) | kube-bench job | 0 | Engine mới Ready lúc 06:18:10. **Scan 5 valid: `KYV-disallow-privilege-escalation-b6bb7733` fail → pass; A 8.72 → 16.79** (đúng số dự kiến). B/C không đổi; smoke PASS 15/15. **DoD 5 đạt.** |
| **2026-12-04 06:21** | **`aws-down.sh --yes`** (giai đoạn C, theo kế hoạch buổi) | xoá lớp tạo-huỷ | dừng tính tiền | **exit 0, 1857s** (06:21:10 → 06:52:07).<br>Xoá app ~7 phút: `platform-namespace` chờ namespace `monitoring`, bị PVC của StatefulSet giữ. LB/PV 0. Destroy 02: 46 (~22 phút). Destroy 01: 19 (~1,5 phút). Không mồ côi.<br>Kiểm CLI độc lập: không còn EKS/EC2/VPC/NAT/EIP/ELB/EBS/ENI/log group. Lớp nền còn: 6 ECR, S3 state, role CI, OIDC, 6 SSM (thêm `/idp/backstage/compliance-engine-url` do aws-up ghi).<br>Tính tiền ~04:51 → 06:52 (~121 phút) ≈ **$0.71**. Evidence `20261204T062110Z-down/` |
- [x] Giai đoạn B (EKS):
  - 22/22 app Synced/Healthy, smoke PASS 15/15. **DoD 3 đạt.**
  - Vòng E2E: scan 2 → scan 5, finding fail → pass, A 8.72 → 16.79. **DoD 5 đạt.**
  - Phát sinh lỗi engine (ReplicaSet cũ che bản sửa), sửa ở PR #13.
  - Chi tiết: `context/2026-12-04_aws-lab-3-argocd-e2e.md`.
- [x] Giai đoạn C: `aws-down` OK (1857s, không mồ côi); SETUP (Troubleshooting, thời gian, chi phí); context log; `graphify update .`

### Bảng DoD tổng hợp lab 2 + lab 3 (8 mục của `aws-session-2-prompt.md`)
| # | DoD | Trạng thái | Kiểm chứng | Evidence |
|---|---|---|---|---|
| 1 | Điểm đáng tin (5.2) | **Đạt** (lab 2) | pytest; scan có `valid`/`coverage`; scan 2/4/5 trên EKS đều `valid=true` với 3 nguồn `ok` | `context/2026-12-02_score-semantics-5-2-5-3.md`, `20261204T045000Z-up/scan.json` |
| 2 | Điểm theo workload (5.3) | **Đạt** (lab 2); lab 3 sửa thêm phần gộp ReplicaSet cũ (PR #13) | 3 điểm A/B/C riêng; hạ tầng chỉ từ kube-bench; `GET /scores` trả scope cluster | `workloads.json`, `infrastructure.json` trong các thư mục smoke |
| 3 | EKS: mọi app Synced/Healthy, smoke PASS | **Đạt (lab 3)**. Lab 2 chưa đạt vì Kyverno OutOfSync; PR #11 sửa | 22/22 Synced/Healthy lúc 05:24:35; Kyverno vẫn Synced ở lần reconcile sau; smoke PASS 15/15 (3 lần) | `20261204T045000Z-up/argocd-apps.txt`, `result.txt` |
| 4 | Thứ hạng thật A < C < B, finding theo nguồn | **Đạt** | Lab 2: 4.62 < 34.49 < 69.23. Lab 3: 8.72 < 34.49 < 69.23. B chỉ Fair vì 276 CVE | `scores-abc.md`, `findings-<workload>-<source>.json` |
| 5 | Vòng E2E sửa lỗi qua GitOps | **Đạt (lab 3)** | Scan 2 → scan 5: `KYV-disallow-privilege-escalation-b6bb7733` fail → pass, A 8.72 → 16.79; B/C không đổi | `20261204T054500Z-e2e/` (README, compare, recommendation, digest, timeline) |
| 6 | Evidence | **Đạt** | Timings up/down, digest image/engine, scan ID + timestamp, bảng trước/sau | `docs/evidence/aws/20261202T*`, `20261204T*` |
| 7 | Tài liệu | **Đạt** | SETUP: Troubleshooting thật, thời gian, chi phí lab 1–3; progress; context log. Buổi này không đổi trạng thái audit (5.2/5.3 đã đóng ở lab 2) | `docs/SETUP.md`, `context/` |
| 8 | aws-down sạch, lớp nền còn | **Đạt** (lab 2 + lab 3) | Script + kiểm CLI độc lập | `20261204T062110Z-down/cli-check-after.txt` |

## Bước tiếp theo (cập nhật 2026-12-04)
1. Quyết định revert PR #12, để A về lại đối chứng Poor cho các lần thực nghiệm sau.
2. Recommendation `WS-002`: template gộp fix `runAsNonRoot` của rule khác. Nên tách template theo rule.
3. Route recommendation nhận id DB, không nhận `finding_id`. Cần kiểm lại phía Backstage plugin (audit 5.1).
4. Pin digest cho `nginx:latest` (workload A) nếu cần so điểm giữa các buổi.
5. Tuỳ chọn: trivy `ClientServer` (report A/B/C đến chậm ~14 phút).

## 2026-12-04 — buổi Backstage (workspace + dashboard dữ liệu thật)
- Prompt: `docs/plans/backstage-session-prompt.md`. Bắt đầu từ `main` = `d815a20`, không PR mở, CI main xanh.
- **Hiện trạng đo đầu buổi:**
  - Backstage mới nhất **v1.57.4** (2026-11-27). Template `create-app` yêu cầu Node `^24.15.0 || ^26.13.0`, `yarn@4.13.0`, React 18. Có 3 template: `default-app` (new frontend system), `legacy-app`, `next-app`.
  - Plugin pin React 17, `core-components ^0.14` (mới nhất 0.18.16, peer React 17 hoặc 18), `cli ^0.26` (mới nhất 0.36.8).
  - Máy: Windows Node 20.18, không Yarn, không Docker. WSL Ubuntu-22.04: không Node/Docker/gcc, ~6 GB RAM, 4 CPU.
- **Phạm vi (người dùng chốt 2026-12-04):**
  1. Backstage chạy trên **EC2 như thiết kế** (`aws-up --with-backstage`). Image build ở CI, push **ECR repo `backstage` mới** (đổi lớp nền 03-ecr: plan rồi hỏi trước khi apply), EC2 chỉ pull.
  2. Thêm **job CI kiểm dashboard** trước khi tốn AWS: compose engine fixture + Postgres + Redis + image Backstage, `POST /scans`, proxy trả 200, ảnh chụp Playwright làm artifact. Kiểm bằng browser thật vẫn làm trên EC2.
  3. **v1.57.4, template `legacy-app`** (`createApp` + `EntityPage`): plugin viết theo kiểu cũ nên ít sửa nhất. Node 24 cài vào WSL `~/tools` (tarball nodejs.org, kiểm sha256); Node 20 trên Windows giữ nguyên.
  4. Đăng nhập **guest** (chỉ cho lab). GitHub OAuth (#25) để sau. **Golden Path #27 ngoài phạm vi**: chỉ cần template hiện ở Create.
  5. **Workload A giữ trạng thái đã sửa** (PR #12, `allowPrivilegeEscalation: false`), không revert.
  - Hệ quả: không có bước "chạy local có dữ liệu" trên máy (không Docker, ràng buộc testable-rebuild giữ nguyên). Giai đoạn B thay bằng job CI; giai đoạn C (EKS + EC2) bắt buộc để có DoD 3/6.

### Kết thúc buổi Backstage 2026-12-04 (người dùng dừng, chưa xong giai đoạn C/D)
- **Nhánh `feat/backstage-workspace`:** đã push, **chưa mở PR, chưa merge**.
  - Commit cuối: "test(backstage-e2e): record every HTTP >=400 response". Run CI 47311612274 lúc dừng vẫn `in_progress`, chưa xem kết quả.
  - Run xanh gần nhất có evidence: 47310276590 (`b4fefa0`), 15/15 job.
- **Đã đạt (DoD, trong CI với dữ liệu fixture):**
  1. Workspace v1.57.4 legacy-app, `yarn.lock`, tsc/lint/build:backend chạy được.
  2. Route `/compliance`, card trên EntityPage, proxy có auth, `contract:build`.
  3. Dữ liệu trên UI:
     - cluster 35;
     - A 0 / B 100 / C 34.49;
     - infrastructure 55;
     - lọc theo workload;
     - rule SC-002;
     - domain không `ok` hiện "—", không hiện 100.
  4. Catalog: System + 5 Component, `argocd/app-name` đúng, template hiện ở Create.
  5. Dockerfile build được; job `backstage` và `backstage-e2e` xanh. Chưa push image.
- **Evidence:** `docs/evidence/backstage/20261204T095027Z-ci-e2e/` (README, `api-checks.txt` 20/20 PASS, 6 ảnh chụp).
- **Kiểm AWS chỉ đọc lúc dừng buổi** (profile `idp`, `us-east-1`):
  - không có EKS cluster, EC2 đang chạy hay NAT gateway;
  - phần Elastic IP và các mục sau chưa kiểm xong (lệnh EC2 chậm, đã dừng giữa chừng).
  - Buổi này **không chạy lệnh AWS nào làm thay đổi tài nguyên**: chưa plan/apply 03-ecr, chưa `aws-up`.
  - Lưu ý: CLI có credentials nằm trong WSL (`~/tools/aws-cli/v2/2.22.0/bin/aws`, `AWS_PROFILE=idp`). CLI trên Windows không có credentials.
- **Việc còn lại, theo thứ tự:**
  1. Xem run 47311612274 và file `http-errors.json` để tìm URL của lỗi 404 trong console, rồi sửa nếu do app gây ra.
  2. Mở PR `feat/backstage-workspace` → `main`. **Hỏi người dùng trước khi merge.**
  3. Giai đoạn C, hỏi trước từng bước:
     - `terraform plan` rồi apply lớp nền 03-ecr (repo `backstage`) và 04-oidc;
     - merge để `ci-backstage` push image;
     - `aws-up --dry-run --with-backstage` → hỏi → `aws-up --yes --with-backstage`;
     - mở dashboard bằng browser thật với dữ liệu EKS, lưu evidence;
     - `aws-down`, kiểm CLI độc lập.
  4. Giai đoạn D:
     - viết lại mục Backstage trong `docs/SETUP.md` theo lệnh đã chạy thật;
     - cập nhật `backstage/README.md`;
     - bảng trạng thái #22–#26 và 5.1;
     - chạy `graphify update .`.
  5. Ngoài phạm vi Backstage, làm ở buổi engine: recommendation SC-002 cho CVE đính kèm YAML `disallow-latest-tag` (chọn template sai).

### 2026-12-07 — tiếp buổi Backstage: PR #14 và lớp nền ECR
- Run CI 47311612274 (`eccccfe`) xanh 15/15. `http-errors.json` chỉ có 503 của `/ai/summary`; lỗi 404 không xuất hiện lại, chưa xác định được URL.
- Đã mở PR #14 (`feat/backstage-workspace` → `main`), 14 check xanh. **Chưa merge** (chờ người dùng đồng ý).

Nhật ký lệnh AWS (WSL, `AWS_PROFILE=idp`, `us-east-1`; giờ UTC):

| Thời điểm | Lệnh | Tạo/sửa tài nguyên | Chi phí | Kết quả |
|---|---|---|---|---|
| 2026-12-07 01:53 | `aws-foundation-up.sh --dry-run` (nhánh `feat/backstage-workspace`) | không | 0 | exit 0. 00-bootstrap không đổi; **03-ecr 2 add/0/0** (repo `retail-store/backstage` + lifecycle policy); 04-oidc không đổi (repo chưa có); SSM giữ 5, bỏ qua 2 tuỳ chọn |
| 2026-12-07 01:56 | `terraform apply` 03-ecr từ plan file đã lưu (người dùng đồng ý) | repo ECR `retail-store/backstage`, lifecycle policy | 0 khi repo trống; lưu trữ tính theo GB | **2 added, 0 changed, 0 destroyed** |
| 2026-12-07 01:57 | `terraform plan` rồi `apply` 04-oidc từ plan file đã lưu (người dùng đồng ý) | sửa `aws_iam_role_policy.ecr_push` | 0 | **0 added, 1 changed, 0 destroyed**: thêm ARN repo `backstage` vào quyền push của role `github-actions-idp-compliance-scorecard` |
| 2026-12-07 01:59 | Kiểm độc lập bằng CLI + plan lại | không | 0 | 7 repo, đều `scanOnPush=true`, AES256; repo `backstage` 0 image, 2 rule lifecycle; policy có đủ 7 ARN; plan lại 03-ecr và 04-oidc đều **No changes** |

- Lưu ý cho runbook: chạy terraform trực tiếp cho 04-oidc cần `TF_VAR_state_bucket` (do `scripts/lib.sh` đặt), nếu không sẽ báo thiếu biến `state_bucket`.
- **Việc tiếp theo:**
  1. Hỏi người dùng rồi merge PR #14; `ci-backstage` build và push image.
  2. Chạy `aws-up --dry-run --with-backstage` → hỏi → `aws-up --yes --with-backstage`.
  3. Kiểm dashboard trên EC2 bằng browser thật, lưu evidence.
  4. Chạy `aws-down`.

### 2026-12-07 (tiếp) — merge PR #14, #15; image Backstage lên ECR; dry-run aws-up
- **PR #14 merge `83ec480`** (người dùng đồng ý). Nhánh `feat/backstage-workspace` đã xoá.
  - Vì PR sửa mô tả trong `_build-push.yml` dùng chung, 5 service và engine cũng build lại, push tag `83ec480` và commit tag vào GitOps (6 commit `[skip ci]`). Cả 6 workflow xanh.
  - `CI — backstage` (run 47732785182) **fail ở Trivy gate, image không được push**: 2 CRITICAL đã có bản sửa, `tar` 6.2.1 (CVE-2026-59873), ở `node-gyp/node_modules/tar` và `cacache/node_modules/tar`.
  - Nguồn: `node-gyp@^10.0.0` do scaffold khai báo ở `backstage/package.json` và `packages/backend/package.json`. Code runtime đã dùng `tar` 7.5.24.
  - Job e2e trong `validate` quét Trivy ở chế độ report-only nên không chặn trước khi merge.
- **PR #15 merge `db2b62c`** (người dùng đồng ý): `node-gyp` → `^13.1.0`, lockfile chỉ còn `tar@7.5.24`, bỏ `cacache`.
  - `CI — backstage` (run 47735519873) xanh: build → Trivy gate → push.
  - ECR `retail-store/backstage:db2b62c`, 305 MB nén, digest `sha256:c167735d…0d425`.
- **`validate` trên `main` `db2b62c` (run 47735519797) fail ở `backstage-e2e`:** kiểm catalog ra 0 entity.
  - Nguyên nhân là race trong test: Backstage ready sau 8 giây, script hỏi catalog 1 giây sau, khi catalog chưa nạp xong location file.
  - Sửa ở **PR #16** (`fix/backstage-e2e-catalog-wait`): chờ đủ entity, tối đa 120 giây. Chưa merge.

Nhật ký lệnh AWS (WSL, `AWS_PROFILE=idp`; giờ UTC):

| Thời điểm | Lệnh | Tạo/sửa tài nguyên | Chi phí | Kết quả |
|---|---|---|---|---|
| 2026-12-07 02:31 | (CI) `CI — backstage` push image | image `retail-store/backstage:db2b62c` trong ECR | lưu trữ ECR ~0.3 GB | push xong, qua Trivy gate |
| 2026-12-07 02:36 | `aws-up.sh --dry-run --with-backstage` (code = `main` `db2b62c`) | không | 0 | **exit 0**. Preflight pass: 6 image `83ec480` + `backstage:db2b62c` có trong ECR; port 7007 sẽ chỉ mở cho IP máy chạy script (/32). 01-network plan **19 add/0/0**. Không plan được 02-cluster-eks và 05-backstage-ec2 vì 01 chưa có resource (remote state rỗng). Evidence `docs/evidence/aws/20261207T023631Z-up/` |

- **Rủi ro còn lại:** `05-backstage-ec2` (userdata mới, EIP association, pull image từ ECR) chưa từng được plan hay apply với AWS thật. Lần `aws-up --yes --with-backstage` đầu tiên có thể lỗi ở bước này.
- **Việc tiếp theo:** merge PR #16 (hỏi trước) → hỏi người dùng → `aws-up.sh --yes --with-backstage` (≈ $0.35/giờ cho EKS + NAT, cộng EC2 t3.medium) → kiểm dashboard bằng browser → `aws-down.sh`.

### Kết thúc phiên 2026-12-07 (người dùng dừng trước giai đoạn C)
- **PR #16 merge `ed5d583`** (người dùng cho phép merge khi kết thúc phiên): `scripts/backstage-e2e.sh` chờ catalog nạp đủ entity trước khi kiểm. CI của PR: 28 check xanh; `timings.txt` có thêm mốc `catalog_ingested`.
- **Repo:** không PR mở, chỉ còn nhánh `main`.
- **AWS lúc dừng** (kiểm CLI chỉ đọc, 2026-12-07 02:50 UTC, mọi lệnh rc=0):
  - không có EKS, EC2, NAT gateway, Elastic IP, load balancer, VPC lab hay EBS volume;
  - ECR `retail-store/backstage` có 1 image, tag `db2b62c`.
  - Chỉ còn lớp nền. **Chưa chạy `aws-up --yes`** trong cả hai phiên Backstage.
- **Trạng thái DoD buổi Backstage:**

| # | Hạng mục | Trạng thái | Kiểm chứng |
|---|---|---|---|
| 1 | Workspace + `yarn.lock`, tsc/build | **Đạt** | CI job `backstage` |
| 2 | Route, card EntityPage, proxy, contract build | **Đạt** | CI `backstage`, `backstage-e2e` |
| 3 | Dashboard hiển thị dữ liệu, kiểm bằng browser | **Đạt với fixture trong CI** (Chromium/Playwright); **chưa đạt với dữ liệu EKS** | `docs/evidence/backstage/20261204T095027Z-ci-e2e/` |
| 4 | Catalog + template ở Create | **Đạt** | `api-checks.txt` |
| 5 | Dockerfile build, CI xanh, image | **Đạt**; image đã push sau khi người dùng đồng ý | `CI — backstage` run 47735519873 |
| 6 | EKS + EC2 | **Chưa làm** | — |
| 7 | Evidence | **Một phần** (CI, dry-run) | `docs/evidence/backstage/`, `docs/evidence/aws/20261207T023631Z-up/` |
| 8 | SETUP, README, bảng #22–#26 và 5.1 | **Chưa làm** | — |

- **Phiên tiếp theo:** dùng `docs/plans/backstage-session-2-prompt.md`.

## 2026-12-07 — buổi Backstage 2 (EKS + EC2, giai đoạn C và D)
- Prompt: `docs/plans/backstage-session-2-prompt.md`. Bắt đầu từ `main` = `4a821fe`, sạch, không PR mở, chỉ còn nhánh `main`. `validate` trên `4a821fe` xanh (run 47738394602).
- **Ghi chú đọc code trước khi dựng:**
  - `infrastructure/05-backstage-ec2/variables.tf` mặc định `instance_type = "t3.small"`; `aws-up.sh` không truyền loại khác. Mục "2026-12-07 (tiếp)" ở trên ghi `t3.medium` là chưa khớp code.
  - Dry-run dừng sau `01-network` khi state rỗng, nên `05-backstage-ec2` chỉ được apply lần đầu ở bước 5 của `aws-up --yes`, không có plan trước.
  - `userdata.sh.tftpl` dùng `set -euo pipefail` và chỉ chạy một lần; EIP được gắn sau khi instance boot.
- **Account id trong repo public:** `steps.log` do `aws-up.sh` sinh ghi account id. Đã che trong evidence của buổi này trước khi commit. 29 file đã commit từ các buổi trước vẫn chứa account id (gồm evidence cũ và context log); chưa xử lý, chờ người dùng quyết định.

Nhật ký lệnh AWS (WSL, `AWS_PROFILE=idp`, `us-east-1`; giờ UTC):

| Thời điểm | Lệnh | Tạo/sửa tài nguyên | Chi phí | Kết quả |
|---|---|---|---|---|
| 2026-12-07 03:01 | `aws sts get-caller-identity` và kiểm chỉ đọc (EKS, EC2, NAT, EIP, ELB, ECR) | không | 0 | user IAM `idp`; người dùng xác nhận account. Không có EKS, EC2, NAT, EIP, load balancer. ECR `retail-store/backstage:db2b62c` |
| 2026-12-07 03:03 | `aws-up.sh --dry-run --with-backstage` (code = `main` `4a821fe`) | không | 0 | **exit 0**. Preflight pass: 6 image `83ec480` + `backstage:db2b62c`; port 7007 chỉ mở cho IP máy chạy script (/32). 01-network plan **19 add/0/0**. Không plan được 02-cluster-eks và 05-backstage-ec2 (state 01 rỗng). Evidence `docs/evidence/aws/20261207T030351Z-up/` |
| 2026-12-07 03:06 | `TF_VAR_instance_type=t3.medium aws-up.sh --yes --with-backstage` (người dùng đồng ý; code = `main` `54fbac6`) | VPC + NAT + EIP, EKS + node group, Argo CD + root app, internal Classic LB của engine, EC2 Backstage `t3.medium` + EIP | ≈ $0.40/giờ cho đến khi `aws-down.sh` xong | đang chạy (cập nhật ở dòng dưới khi xong) |
| 2026-12-07 03:27 | (kết quả lệnh 03:06) | 01-network 19 added; 02-cluster-eks tạo xong EKS, node group, add-on | đang tính tiền | **exit 1** ở `02-cluster-eks`: `helm_release.argocd` và `kubernetes_service_account_v1.cluster_autoscaler` báo `Unauthorized`. Token của `data.aws_eks_cluster_auth` được đọc lúc 03:09 (đầu apply), hạn 15 phút; EKS mất 13m21s + node group 1m46s + add-on nên token hết hạn trước khi cài Argo CD. Chưa có Argo CD, chưa có EC2 |
| 2026-12-07 03:28 | chạy lại `TF_VAR_instance_type=t3.medium aws-up.sh --yes --with-backstage` (cùng lệnh đã được đồng ý; apply đọc token mới) | Argo CD + root app, service account autoscaler, internal Classic LB, EC2 Backstage + EIP | như trên | đang chạy |
| 2026-12-07 03:51 | (kết quả lệnh chạy lại 03:28) | 02-cluster-eks 3 added (Argo CD, root app, service account autoscaler); 05-backstage-ec2 9 added | đang tính tiền | **exit 0** sau 1396s. 22 app Synced/Healthy; smoke PASS 15/15; Backstage readiness 200. Dashboard trắng trong browser do CSP `upgrade-insecure-requests` (PR #17, merge `81c286a`, người dùng đồng ý) |
| 2026-12-07 04:06 | `backstage/scripts/deploy.sh 81c286a` | không | 0 | **lỗi** `InvalidInstanceId`: EC2 không đăng ký với SSM vì Terraform chọn AMI `al2023-ami-minimal-*` (không có amazon-ssm-agent). EC2 vẫn chạy image `db2b62c` |
| 2026-12-07 04:43 | `TF_VAR_instance_type=t3.medium aws-up.sh --yes --with-backstage --skip-smoke` từ branch `fix/eks-exec-token-proxy-check` (PR #18, `848dbd5`; người dùng đồng ý) | thay EC2 Backstage (AMI chuẩn, image `81c286a`) và `aws_eip_association`; plan 2 add/0/2 destroy, Elastic IP giữ nguyên | như trên | đang chạy |
| 2026-12-07 04:50 | (kết quả lệnh 04:44) | thay `aws_instance.backstage` và `aws_eip_association` | đang tính tiền | **exit 0** sau 393s. 01-network và 02-cluster-eks 0/0/0 (provider exec chạy thật); 05-backstage-ec2 2 added/2 destroyed. EC2 mới: AMI `al2023-ami-2023.12.20261204.0-kernel-6.12-x86_64`, SSM Online, readiness 200 sau 2m15s, CSP không còn `upgrade-insecure-requests`. Evidence `docs/evidence/aws/20261207T044419Z-up/` |
| 2026-12-07 05:10 | `backstage/scripts/deploy.sh 0a13468` (sau khi merge PR #19, người dùng đồng ý) | không (đổi image trên EC2 qua SSM Run Command) | 0 | **rc 0** lúc 05:10:07; readiness 200 lúc 05:10:10; bundle `main.2a28c5ce4190.js` |
| 2026-12-07 05:15 | Nút **Scan Now** trên dashboard (`POST /scans` qua proxy) | không (một scan mới trong DB của engine) | 0 | 202; scan 5 toàn cluster, hợp lệ, coverage 1.0. Cần vì scan 4 (CronJob 05:00) mất nguồn Kyverno do API server trả 429 |
| 2026-12-07 06:02 | `aws-down.sh --dry-run` | không | 0 | **exit 0**. Plan destroy: `05-backstage-ec2` 9, `02-cluster-eks` 46, `01-network` 19. Evidence `docs/evidence/aws/20261207T060215Z-down/` |
| 2026-12-07 06:38 | `aws-down.sh --yes` (người dùng đồng ý; code = `main` `8e194f6`), rồi kiểm CLI độc lập | huỷ EC2 Backstage + EIP, EKS + node group, Argo CD, load balancer, NAT, VPC. Giữ lớp nền (state bucket, ECR, OIDC, SSM) | dừng ≈ $0.40/giờ; đã chạy từ 03:07, khoảng 3,5 giờ ≈ $1.4 | đang chạy (cập nhật ở dòng dưới khi xong) |
| 2026-12-07 06:58 | (kết quả lệnh 06:38) và kiểm CLI độc lập lúc 06:58:44 | đã huỷ: `05-backstage-ec2` 9, `02-cluster-eks` 46, `01-network` 19 | dừng tính tiền lúc 06:58; cả buổi 03:07 → 06:58 ≈ 231 phút ≈ $1.5 (ước tính, chưa đối chiếu hoá đơn) | **exit 0** sau 1178s (Backstage 252s, EKS tới 1093s, network tới 1164s). Script không thấy tài nguyên mồ côi. Kiểm độc lập: 0 EKS, 0 EC2, 0 NAT, 0 EIP, 0 load balancer, 0 VPC ngoài mặc định, 0 EBS, 0 ENI, 0 log group `/aws/eks`; state của ba layer rỗng. Lớp nền còn: bucket state, 7 repo ECR, OIDC GitHub, 6 tham số SSM. 7 KMS key đang chờ xoá (7 ngày). Evidence `docs/evidence/aws/20261207T063834Z-down/` |

- **PR đã merge trong buổi (người dùng đồng ý từng PR):** #17 `81c286a` (CSP), #18 `2bbbda7` (token EKS bằng exec, kiểm proxy chấp nhận 404 chưa có scan, AMI chuẩn + cài SSM agent), #19 `0a13468` (polyfill `crypto.randomUUID`, findings lọc theo scan đang hiển thị). Nhánh đã xoá.
- **Lỗi tìm được bằng browser thật trên EC2 (CI e2e trên localhost không lộ):**
  1. CSP `upgrade-insecure-requests` → JS/CSS lỗi `ERR_SSL_PROTOCOL_ERROR`, trang trắng. Sửa ở PR #17.
  2. `crypto.randomUUID is not a function` (origin HTTP trên IP không phải secure context) → trang trắng sau khi đăng nhập guest. Sửa ở PR #19 (polyfill).
  3. Bảng findings cộng dồn mọi scan: workload A hiện 105 dòng = 35 × 3 scan, vì plugin gọi `/findings` không kèm `scan_id` và engine tự scan 30 phút một lần (scan 2 lúc 04:00, scan 3 lúc 04:30, đều toàn cluster). Sửa ở PR #19.
- **Dò trước DoD 2 với polyfill tiêm tạm qua công cụ debug (chưa phải evidence):** cluster 18/100 Poor (scan 3); hạ tầng 28.75; A 8.08, B 69.23 (Fair, Supply Chain = 0), C 34.49; recommendation WS-001 cho `require-run-as-non-root`; card trên entity `ui` hiện điểm toàn cluster; template `new-microservice` có ở Create.
- **DoD 2 trên image thật `0a13468`, không tiêm gì (05:13–05:22 UTC), evidence `docs/evidence/backstage/20261207T035224Z-eks/`:**
  - Scan 5 (toàn cluster, hợp lệ): cluster 18.46 Poor (CS 28.75, WS 7.89, SC 0, PC 56.39; 4804 finding, 4472 failed, 326 passed, 49 Critical, 564 High); hạ tầng 28.75; A 8.08 Poor (33/35), B 69.23 Fair (279/288), C 34.49 Poor (182/188). Số trên UI trùng response engine; proxy và engine trả dữ liệu giống hệt cho 9 đường dẫn.
  - Bấm `workload-a-poor`: 35 dòng (33 FAIL, 2 PASS; 9 Kyverno, 26 Trivy), request có `scan_id=5`. Recommendation WS-001 cho `require-run-as-non-root`. Card trên entity `ui` hiện 18/100. Template có ở `/create`.
  - Console chỉ có 503 của `/ai/summary`; mọi request proxy 200 (POST `/scans` 202).
- **Scan 4 (CronJob 05:00) không hợp lệ:** collector Kyverno nhận `429 "storage is (re)initializing"` (`Retry-After: 1`) khi đọc `ClusterPolicyReport` và không thử lại. Engine ghi `valid=false`, coverage 0.35; dashboard hiện "no data" cho A/B/C (đúng theo sửa đổi audit 5.2). Còn lại: thẻ điểm cluster vẫn hiện 29/100 kèm "coverage 35%", biểu đồ xu hướng vẽ scan không hợp lệ như điểm thường, Domain Breakdown vẽ miền lỗi là 0. Chưa sửa.
- **Sau khi huỷ (06:58 UTC):**
  - Commit tài liệu `383d639` có sửa `backstage/README.md` nên kích hoạt `CI — backstage` (path `backstage/**`) và push thêm image `retail-store/backstage:383d639` lên ECR. Image này giống `0a13468` về code. Workflow chưa loại trừ file `.md`.
  - Tham số SSM `/idp/backstage/compliance-engine-url` còn giữ URL của load balancer đã huỷ; `aws-up.sh` ghi đè ở lần dựng sau.
  - ECR `retail-store/backstage` có 4 tag: `db2b62c`, `81c286a`, `0a13468`, `383d639`.
- **Còn lại ở plugin (chưa sửa):** khi trang vừa tải, plugin gửi một request `/findings?limit=200` không có `scan_id` trước khi biết scan đang hiển thị (thừa, bảng đúng sau request thứ hai).

### Bảng trạng thái audit #22–#27 và 5.1 sau buổi Backstage 2 (2026-12-07)

| Mục | Trạng thái | Kiểm chứng | Hạn chế còn lại |
|---|---|---|---|
| #22 Workspace Backstage, Dockerfile | **Đạt** | CI `backstage`, `CI — backstage` (Trivy gate, push ECR); image chạy trên EC2 | — |
| #23 Port và URL | **Đạt** | Một port 7007 trên EC2; readiness 200 trên `http://<eip>:7007` | Callback OAuth chưa dùng (xem #25) |
| #24 EC2 → compliance engine | **Đạt** | Proxy trên EC2 qua internal Classic LB: 401 không token, 200 với token guest; dữ liệu trùng response engine | LB chỉ trong VPC; plugin Argo CD chưa cài nên chưa có đường EC2 → Argo CD |
| #25 Annotation Argo CD, Group, OAuth | **Một phần** | `argocd/app-name: retail-store-*` và Group `platform-team` có trong catalog (API catalog trên EC2) | GitHub OAuth và sign-in resolver chưa làm; đăng nhập guest chỉ cho lab |
| #26 Template được đăng ký | **Đạt** | "Create a New Microservice" hiện ở `/create` trên EC2 | Chưa chạy template (xem #27) |
| #27 Golden Path tạo service chạy được | **Chưa làm** (ngoài phạm vi) | — | Skeleton thiếu source; cần GitHub token, ECR/OIDC cho repo mới |
| 5.1 Contract API ↔ plugin | **Đạt cho các luồng dashboard dùng** | `contract:build` trong CI; trên EC2: scores, workloads, infrastructure, findings, rule recommendation đều 200 và hiển thị đúng | Luồng AI (`/ai/*`) chưa kiểm vì không có `GEMINI_API_KEY`; card trên entity vẫn hiện điểm toàn cluster, chưa map entity sang workload; recommendation SC-002 cho CVE đính kèm YAML không khớp (lỗi engine) |

## Bước tiếp theo (cập nhật 2026-12-07, sau buổi Backstage 2)
- Buổi kế tiếp: "điểm số đáng tin". Prompt: `docs/plans/scoring-session-prompt.md`.
  1. Người dùng chọn phương án chấm miền Supply Chain (đổi công thức cho nguồn chỉ báo lỗi, đổi image workload, hoặc cả hai).
  2. Collector thử lại khi API server trả 429/503.
  3. Dashboard hiển thị rõ scan không hợp lệ.
  4. Một lần lab EKS ngắn để xác nhận điểm A/B/C trên cluster thật.
- Sau đó mới tới nhánh AI (audit 5.4), GitHub OAuth (#25), Golden Path (#27).
- AWS: chỉ còn lớp nền (kiểm CLI 2026-12-07 07:08 UTC).

## 2026-12-10 — buổi "điểm số đáng tin", phần 1 (dừng vì đầy context)
- Prompt: `docs/plans/scoring-session-prompt.md`. Không chạy lệnh AWS nào.
- **Người dùng chốt:**
  - Supply Chain chấm bằng check theo image (P2).
  - Bộ đếm chỉ đếm check; CVE là chi tiết, không chấm.
  - B dùng image hiện hành.
  - Ngưỡng: A < 60, B ≥ 90, A < C < B.
- **Branch `feat/sc-image-checks`** (4 commit, CI `validate` xanh, chưa mở PR): P2, collector thử lại khi 429/503, dashboard hiện rõ scan không hợp lệ, job Trivy `experiment-images`. Chi tiết trong 3 context log `context/2026-12-10_*.md` trên branch.
- **Còn treo:** image `nginx:1.30.9-alpine-slim` của B vẫn có 1 High có bản sửa (busybox), nên B = 86.15 Good, chưa đạt ≥ 90. Ba phương án đang chờ người dùng chọn; khuyến nghị là tự build image B trong CI, cần apply `03-ecr` và `04-oidc`.
- **Buổi kế tiếp:** `docs/plans/scoring-session-2-prompt.md`.

## 2026-12-10 — buổi "điểm số đáng tin", phần 2 (lab EKS)
- Prompt: `docs/plans/scoring-session-2-prompt.md`.
- **Người dùng chốt image B: phương án 1a.** Tự build trong CI (`ci-workload-b.yml`): `nginx:1.30.9-alpine-slim` ghim digest + `apk upgrade`, Trivy chặn CVE CRITICAL/HIGH có bản sửa, push ECR `retail-store/workload-b-excellent`. Chi tiết: `context/2026-12-10_workload-b-ecr-image.md`.
- **PR #20** (`feat/sc-image-checks`, 4 + 4 commit) squash-merge thành `c8b4ebf`; branch đã xoá. Workflow sau merge đều xanh:
  - `CI — workload-b`: gate 0/0/0, image `c8b4ebf-1`, bot commit `ae13203` ghim digest.
  - `CI — compliance-engine`: tag `c8b4ebf`, bot commit `01b8c34`.
  - `CI — backstage`: image `c8b4ebf`.
  - `validate`.

Nhật ký lệnh AWS (WSL, `AWS_PROFILE=idp`, `us-east-1`; giờ UTC):

| Thời điểm | Lệnh | Tạo/sửa tài nguyên | Chi phí | Kết quả |
|---|---|---|---|---|
| 2026-12-10 03:45 | `terraform plan` 03-ecr, 04-oidc (cờ như `aws-foundation-up.sh --dry-run`) | không | 0 | 03-ecr 2 add; 04-oidc no changes (remote state chưa có repo mới) |
| 2026-12-10 03:54 | `terraform apply` 03-ecr (người dùng đồng ý) | repo ECR `retail-store/workload-b-excellent` + lifecycle policy | theo GB lưu (vài MB) | **2 added**, 0 changed, 0 destroyed |
| 2026-12-10 04:00 | `terraform apply` 04-oidc (người dùng đồng ý, sau khi xem plan) | policy `ecr-push-retail-store` thêm ARN repo mới | 0 | **0 added, 1 changed**, 0 destroyed; policy có đủ 8 repo |
| 2026-12-10 04:15 | `aws sts get-caller-identity` | không | 0 | user IAM `idp`; người dùng xác nhận account |
| 2026-12-10 04:16 | `aws-up.sh --dry-run --with-backstage` (code = `main` `01b8c34`) | không | 0 | **exit 0**. Preflight pass: 5 service `83ec480`, `compliance-engine:c8b4ebf`, `workload-b-excellent:c8b4ebf-1`, `backstage:c8b4ebf`; port 7007 chỉ mở cho IP máy chạy (/32). 01-network plan **19 add/0/0**; 02 và 05 không plan được (state 01 rỗng). Evidence `docs/evidence/aws/20261210T041649Z-up/` |
| 2026-12-10 04:22 | `TF_VAR_instance_type=t3.medium aws-up.sh --yes --with-backstage` (người dùng đồng ý) | VPC + NAT + EIP, EKS + node group, Argo CD + root app, internal Classic LB của engine, EC2 Backstage `t3.medium` + EIP | ≈ $0.40/giờ cho đến khi `aws-down.sh` xong | **exit 0, 2217 giây tới Backstage ready** (network 180s, EKS 1323s, Argo CD Healthy 2012s), smoke chạy thêm tới 05:19. **Smoke FAIL** `VulnerabilityReport >= 3` (chỉ 2: A, C) và `3 workload scores, each valid`: B `valid=False`, SC missing, coverage 0.69. Thứ hạng và ngưỡng vẫn PASS nhưng không dùng được vì B mất miền SC. Evidence `20261210T041850Z-up/` (đã che) |
| 2026-12-10 05:20 | `kubectl get/logs` (chỉ đọc): Pod B, VulnerabilityReport, log trivy-operator, log engine | không | đang chạy cluster | Pod B Ready, image `c8b4ebf-1@sha256:32b2…`, ConfigMap, cổng 8080 (audit 5.5 PASS). **Trivy nhận 401 từ ECR với mọi image private** (B, 5 service, engine, add-on EKS). A: 13 CVE đều `UNKNOWN` (giả thuyết mức info đúng). Không có 429 trong log engine. Evidence `trivy-diagnosis.txt` |
| 2026-12-10 05:25 | Mở `http://<backstage-eip>:7007/compliance` bằng browser thật | không | — | Dashboard chạy; thẻ B hiện `SC — (missing)`. 2 ảnh trong `20261210T041850Z-up/screenshots/` |
| 2026-12-10 06:00 | `terraform plan` 02-cluster-eks (branch `fix/trivy-ecr-irsa`) | không | 0 | 4 add/0/0 (role IRSA, policy attachment, namespace, SA) |
| 2026-12-10 06:10 | `terraform import kubernetes_namespace_v1.trivy_system trivy-system` + `apply` 02 (người dùng đồng ý) | role `ecommerce-cluster-trivy-operator` + attachment ECR read-only; namespace thêm vào state | 0 | Import OK; apply tạo role + attachment, **lỗi** `serviceaccounts "trivy-operator" already exists` (SA của chart Helm) |
| 2026-12-10 06:11 | `gh pr merge 21 --squash --delete-branch` (CI 34/34 xanh) | không (GitOps) | 0 | `c0db224` trên `main`; Argo CD sync `platform-trivy-operator`, prune SA của chart |
| 2026-12-10 06:13 | `terraform apply` 02 lần 2, `kubectl -n trivy-system rollout restart deploy/trivy-operator` | SA `trivy-system/trivy-operator` có annotation role | 0 | **1 added**; pod operator có `AWS_ROLE_ARN`, `AWS_WEB_IDENTITY_TOKEN_FILE` |
| 2026-12-10 06:21 | Chờ VulnerabilityReport | không | — | B có report sau ~7 phút (0 CVE); 0 lỗi 401; toàn cluster 34 → 48 report |
| 2026-12-10 06:21 | `smoke.sh` | không | — | **PASS toàn bộ**, scan 5 `valid` (kyverno, trivy, kube-bench ok). A **31.15** Poor (WS 15, SC 75, PC 0), B **100** Excellent (WS 100, SC 100, PC 100, coverage 1.0), C **40.64** Poor (WS 45, SC 20, PC 66.67), hạ tầng 28.75. Evidence `20261210T062126Z-smoke/` (đã che, kèm 2 ảnh dashboard và `trivy-after-irsa.txt`) |
| 2026-12-10 06:25 | `aws-down.sh --dry-run` | không | 0 | exit 0; destroy 05: 9, 02: 50, 01: 19. Evidence `20261210T062549Z-down/` |
| 2026-12-10 06:28 | `aws-down.sh --yes` (người dùng đồng ý) | huỷ 05: 9, 02: 50 (gồm role IRSA, namespace, SA mới), 01: 19 | dừng tính phí giờ | **exit 0, 1215 giây** (xoá app ~2,5 phút, Backstage EC2 222s, EKS tới 1076s, network tới 1199s); không cảnh báo mồ côi. Evidence `20261210T062835Z-down/` |
| 2026-12-10 06:50 | Kiểm CLI độc lập (chỉ đọc) | không | 0 | Không còn EKS, EC2, NAT, EIP, ELB, VPC riêng, EBS, role `ecommerce-*`, alias KMS, log group EKS. Lớp nền còn: 8 repo ECR, bucket state, 1 OIDC provider, 6 tham số SSM `/idp`. `independent-check.txt` |

Bảng DoD buổi "điểm số đáng tin" (2026-12-10, phần 1 + 2):

| Mục | Trạng thái |
|---|---|
| Supply Chain chấm bằng check theo image (P2), CVE chỉ hiển thị | Xong (PR #20), pytest 126 |
| Collector thử lại khi 429/503 | Xong trong code (PR #20); chưa quan sát trên cluster (lab không gặp 429) |
| Dashboard hiện rõ scan không hợp lệ | Xong (PR #20); thấy thật trên EC2: thẻ B `SC — (missing)` trước khi sửa Trivy |
| Image B đạt ngưỡng (phương án 1a) | Xong: image tự build 0 CVE có bản sửa, Pod B Ready (audit 5.5) |
| Trivy quét được image ECR private | Xong (PR #21), kiểm trên EKS |
| Smoke PASS gồm ngưỡng A < 60, B ≥ 90 | **PASS** (scan 5, 06:24) |
| Điểm A/B/C thật | A 31.15 Poor, B 100 Excellent, C 40.64 Poor; cả ba `valid`, coverage 1.0 |
| Evidence đã che, `aws-down`, kiểm CLI độc lập | Xong |

## 2026-12-15 — buổi 6, phần 1

- **Thu hẹp phạm vi buổi 6:** chỉ làm luồng A (AI 5.4), luồng D (dọn dẹp + Q1/Q2/Q5) và một lab EKS trong một session. Luồng B (GitHub OAuth #25) và luồng C (Golden Path #27) chuyển sang buổi 7.
- **Quyết định người dùng chốt:**
  - **Q1 (CVE `UNKNOWN`):** giữ công thức P2 hiện tại, chưa chọn (b). Điều tra nguyên nhân trên CI trước khi chốt cách sửa; sửa kết luận sai "CVE mới chưa được chấm mức".
  - **Q2 (Account id):** chọn (a) che trong HEAD bằng một commit, trừ 3 file GitOps cần account id (`idp-gitops/experiments/workload-b-excellent/deployment.yaml`, `idp-gitops/apps/image-registry.yaml`, `idp-gitops/compliance/compliance-engine/kustomization.yaml`). Không viết lại lịch sử.
  - **Q3, Q4, Q6:** chuyển sang buổi 7.
  - **Q5 (`trivy-operator`):** giữ `Standalone`.
- **Đã làm:**
  - Cập nhật `docs/plans/lab-6-session-prompt.md` theo phạm vi thu hẹp; đính chính kết luận `UNKNOWN` sai trong `CLAUDE.md`, `context/2026-12-10_trivy-ecr-irsa.md`, `context/2026-12-10_sc-image-checks-p2.md`.
  - Điều tra Q1 bằng workflow chẩn đoán `diag-trivy-severity` (run [`49484753304`](https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/49484753304)) trên đúng digest của A và C từ lab 2026-12-10 với Trivy `0.70.0` và `0.76.1` trên cùng DB: **lệch phiên bản Trivy không phải nguyên nhân** (cả hai đều cho 2 High + 5 Medium trên A). Nguyên nhân là lỗi chuyển đổi trong `trivy-operator` `pkg/vulnerabilityreport/io.go#L154` (dùng `VendorSeverity[SeveritySource]`, trả `UNKNOWN` khi `SeveritySource` rỗng trên Debian 13; khớp 55/55 CVE `UNKNOWN` của C trên cluster và upstream issue `#3022`, `#3147`). Chi tiết: `context/2026-12-15_trivy-unknown-severity.md` và `docs/evidence/ci/20261215-trivy-severity/`. Đã xoá nhánh chẩn đoán `diag/trivy-unknown-severity`.
  - Che AWS account id trong HEAD ở 27 file (187 chỗ thay), giữ nguyên 3 file GitOps cần chạy: commit [`b7a7f68`](https://github.com/tranduyloc895/idp-compliance-scorecard/commit/b7a7f68) trên `main`. Chi tiết: `context/2026-12-15_session6-scope-account-id.md`.
  - Mở **PR [#22](https://github.com/tranduyloc895/idp-compliance-scorecard/pull/22)** (`chore/session6-cleanup` — luồng D: mặc định `t3.medium` trong `scripts/aws-up.sh`, cập nhật `docs/SETUP.md`, thêm `check-placeholders.sh` trước bot commit `[skip ci]`); CI `validate` xanh 34/34, đang chờ người dùng duyệt merge.
- **Tài nguyên AWS:** **không chạy lệnh AWS nào** trong phần này.

### Kết thúc phần 1 buổi 6 (2026-12-15)

- **PR #22** squash-merge thành `9e71d7a`; 8 workflow build/push và `validate` xanh. Image mới trong ECR: 6 service/engine tag `9e71d7a`, B tag `9e71d7a-2`, kèm image Backstage.
- **Q1 chốt phương án (c)**, **PR #23** squash-merge thành `18ecf1d`: suy mức CVE từ CVSS v3 khi trivy-operator ghi `UNKNOWN`. pytest 152 passed, CI 34/34.
- Điểm A 17.31 là **dự kiến**, chưa kiểm trên cluster; số đo gần nhất vẫn là A 31.15 / B 100 / C 40.64 (lab 2026-12-10). README của engine đã ghi rõ.
- **Kiểm AWS (chỉ đọc):** không còn EKS, EC2, NAT, EIP, ELB, VPC riêng, EBS, ENI, role `ecommerce-*`. Lớp nền còn 8 repo ECR, bucket state, 1 OIDC provider, 6 tham số SSM. 6 KMS key của các lab trước đang `PendingDeletion`.
- **Đo recommender trên finding FAIL thật:** 13 loại FAIL; 7 policy Kyverno khớp đúng rule; 3 check Trivy và `CIS-3.2.1` khớp sai nội dung; `CIS-3.2.2` và `CIS-3.2.6` chưa có rule.
- **Chưa làm:** luồng A (AI 5.4), rubric, lab EKS. Prompt tiếp theo: `docs/plans/lab-6-session-2-prompt.md`.

## 2026-12-22 — buổi 6, phần 2 (Chặng 1–3: luồng A AI recommender & rubric offline)

- **Quyết định người dùng chốt (K1, K2, model):**
  - **K1 (chấm rubric):** mô hình 2 tầng — Tầng 1 kiểm chứng tự động (JSON schema, YAML parse, no-placeholder, scope, latency, token, chi phí \$/1,000 lượt) + Tầng 2 người dùng chấm tay trên bảng mù có neo 1–5 (`docs/experiments/ai-rubric.md`).
  - **K2 (quy mô):** 20 mẫu (`docs/experiments/sample-findings-20.json`: 18 FAIL thật từ lab 2026-12-10 + 2 unseen ngoài tập luật) × 2 chiến lược (`basic`, `context_enriched`) × 3 lặp = **120 calls AI** + 20 lượt rule. Chấm tay Tầng 2 trên lượt 1 (60 mục).
  - **Model mặc định:** `gemini-3.5-flash-lite` (đã kiểm `models.list()` thật; `gemini-2.5-flash` đã bị Google deprecate và auto-route sang `gemini-3.5-flash-lite` từ 2026-12-01).
  - Người dùng đã thêm `GEMINI_API_KEY` vào `scripts/secrets.env` (git ignore; key thuộc **Free Tier 15 RPM**, \$0). Chưa nạp lên AWS SSM (`ssm-put-secrets.sh` chạy trước lab EKS ngày mai).
- **Chặng 1 — PR [#24](https://github.com/tranduyloc895/idp-compliance-scorecard/pull/24) (`feat/ai-rules`)** squash-merge thành `fd15209` (CI `validate` 34/34; sau merge `validate`, `CI — compliance-engine`, `CI — backstage` đều xanh):
  - Sửa chú thích `tests/test_scorer/test_real_abc.py` (`score` của A lấy từ Trivy CI; `score = 6.5` của C là giả định).
  - Persist `FindingRecord.raw_metadata`, thêm `enrich_workload_metadata()` (truyền `container_name`/`image` từ Trivy sang Kyverno cùng workload), trả `severity_source` + `metadata` qua `/api/v1/findings`, cập nhật contract Backstage (`ComplianceApi.ts`, `adapters.ts`, `contract-check.mjs`), ghi rõ không dùng Alembic trong `compliance-engine/README.md`.
  - Mở rộng `RuleBasedRecommender` 15 → **30 rules** khớp chính xác theo nguồn (8 Kyverno + 1 NetworkPolicy + 3 Trivy P2 image checks + 1 Trivy CVE + 16 CIS Amazon EKS v1.2.0 + 1 CIS 1.2.1), bỏ `security-context-full.yaml`, tách `WS-002` không gộp `runAsNonRoot`, kubelet dùng EKS AL2023 `NodeConfig`, render không còn placeholder, thống nhất CIS K8s v1.8 & CIS EKS v1.2.0 với `prompts.py`. Chi tiết: `context/2026-12-22_ai-rules-and-metadata.md`.
- **Chặng 2 & 3 — PR [#25](https://github.com/tranduyloc895/idp-compliance-scorecard/pull/25) (`feat/ai-recommender`)** squash-merge thành `18f42a3` (CI `validate` 34/34; nhánh đã xoá):
  - Ghi `RecommendationRecord` cho cả rule và AI (kể cả lỗi) với `latency_ms`, `model`, `input_tokens`, `output_tokens` (gồm thinking tokens), `estimated_cost_usd`, `scan_id`, `error`; thêm `GET /api/v1/recommendations/records` và `/export.csv`.
  - Cache theo `scan_id` cho AI summary, remediation plan và AI recommendation; `AIRecommender.health_check()` chuyển sang metadata-only `models.get` (0 token, TTL 60s, không gọi generation).
  - Bổ sung `workload_context` thật vào `context_enriched` prompt, sửa nesting `spec.kubelet.config` cho EKS `NodeConfig`, nhắc 2-space YAML (không tab), thêm `parse_retry_delay_seconds` tôn trọng `retryDelay` 429 và `--retry-failed` trong `compliance-engine/scripts/run_ai_rubric.py`. pytest **199 passed**.
  - **Chặng 3 (thực nghiệm Gemini thật — 120/120 calls AI + 20 rule, lưu tại `docs/evidence/ai/20261222-rubric/`):**
    - `rule_based`: coverage 90.0% (18/20), `auto_pass` 90.0%, latency avg/p50/p95 = **0.49 / 0.48 / 1.00 ms**, **\$0.00 / 1,000 lượt**.
    - `ai_basic`: coverage 100.0%, YAML OK 100.0%, `scope_correct` 86.67%, `auto_pass` 86.67%, latency avg/p50/p95 = **3064.7 / 1630.5 / 8469.2 ms**, avg tokens 712/219, tham chiếu **\$0.76 / 1,000 lượt** (Free Tier \$0).
    - `ai_context_enriched`: coverage 100.0%, **`scope_correct` 100.0%** (60/60), YAML OK 98.33% (59/60, 1 lỗi tab ở S06 trước vá), `auto_pass` **98.33%**, latency avg/p50/p95 = **4038.2 / 2063.3 / 9753.5 ms**, avg tokens 2661/265, tham chiếu **\$1.46 / 1,000 lượt** (Free Tier \$0).
    - Đã xuất bảng chấm mù lượt 1 (`blind_sheet.md`, `blind_scores_template.csv`, `blind_key.json`) để người dùng chấm Tầng 2.
  - Chi tiết: `context/2026-12-22_ai-recommender-tracking-rubric.md`.
- **Tài nguyên AWS:** **không chạy bất kỳ lệnh tạo/đổi/huỷ AWS nào** trong cả buổi (chỉ còn lớp nền như kiểm tra 2026-12-15).
- **Chưa làm (chuyển sang phần 3):** Chặng 4 — nạp key lên SSM (`ssm-put-secrets.sh`), Lab EKS (kiểm Q1 `score` trên `VulnerabilityReport` thật, kiểm AI + 0-token `/health` + CSV export, vòng khắc phục đầy đủ trên A rồi trả A về gốc, cập nhật bảng điểm thật trong `compliance-engine/README.md`, `aws-down.sh` + kiểm CLI độc lập), và giải mã điểm chấm tay Tầng 2 nếu người dùng đã chấm xong. Prompt tiếp theo: `docs/plans/lab-6-session-3-prompt.md`.

## 2026-12-23 — buổi 6, phần 3 (Chặng 4: Lab EKS kiểm Q1 + AI + vòng khắc phục)

Nhật ký lệnh AWS (WSL, `AWS_PROFILE=idp`, `us-east-1`; giờ UTC):

| Thời điểm | Lệnh | Tạo/sửa tài nguyên | Chi phí | Kết quả |
|---|---|---|---|---|
| 2026-12-23 01:50 | `aws sts get-caller-identity`, kiểm chỉ đọc EKS/EC2/NAT/SSM/ECR, `ssm-put-secrets.sh --dry-run` | không | 0 | user IAM `idp` (`<account-id>`, người dùng xác nhận); 0 EKS/EC2/NAT; SSM 6 tham số (chưa có `gemini-api-key`); ECR có `compliance-engine:18f42a3`, `backstage:18f42a3`, `workload-b-excellent:9e71d7a-2` (2026-12-15) |
| 2026-12-23 01:51 | `aws-up.sh --dry-run --with-backstage` | không | 0 | **exit 0**: preflight 8/8 image OK; Backstage `t3.medium`, port 7007 mở `/32`; `01-network` plan **19 add/0/0**; bỏ qua `02`/`05` (state 01 rỗng). Evidence `docs/evidence/aws/20261223T015121Z-up/` (đã che) |
| 2026-12-23 02:01 | `bash scripts/ssm-put-secrets.sh` (người dùng đồng ý `a+b+c`) | thêm SSM SecureString `/idp/compliance/gemini-api-key` (giữ nguyên 6 tham số cũ) | 0 | **exit 0**: SSM hiện đủ **7 tham số** `/idp/...` |
| 2026-12-23 02:01 | `gh workflow run ci-workload-b.yml --ref main` (run `51224017465`, người dùng đồng ý) | rebuild image B mới nhất lên ECR + commit digest vào GitOps | ~vài MB ECR | **PASS** (44s build + 6s update-gitops): 0 CVE CRITICAL/HIGH có bản sửa; image `retail-store/workload-b-excellent:61564db-3`, bot commit `6356851` |
| **2026-12-23 02:41** | **`bash scripts/aws-up.sh --yes --with-backstage`** (người dùng đồng ý `a+b+c`; mặc định `t3.medium` PR #22) | VPC + NAT + EIP, EKS 1.35 + 2× `t3.large`, 7 SSM secrets (gồm `gemini-api-key`), Argo CD + 22 apps, internal CLB, Backstage EC2 `t3.medium` + EIP | **≈ \$0.40/giờ** tới khi `aws-down.sh` xong | **exit 0, 2871s (~47,9 phút gồm smoke)**: network 187s, EKS 1315s, secrets 1396s, 22/22 Argo CD Synced/Healthy 1811s, Backstage ready 2000s (~33,3m), `smoke.sh` **PASS 15/15** (scan 1 valid: **A 31.15**, **C 40.64**, **B 100.0**, infra **28.75**). Quan sát thật `KyvernoCollector` retry 429 ở scan 1 (`retry 1/3 in 1.0s`) và hồi phục OK. Evidence `docs/evidence/aws/20261223T024100Z-up/` (đã che) |
| 2026-12-23 03:30–03:35 | Kiểm tra Q1 CVSS fallback, cluster scan 3/5, `retail-store` scan 4, AI endpoints (`/health`, `/ai/summary`, `/ai/remediation-plan`, 4 finding rule+AI + cache hit, `export.csv`), Backstage EC2 proxy 11/11 routes | không (chỉ đọc + gọi API) | trong giờ lab; Gemini \$0 (Free Tier) | **PASS toàn bộ**: Q1 CRD thật có `score > 0` trên 82/82 `UNKNOWN` của C + 100% `retail-store`, API trả `severity_source: "cvss_fallback"`; A đạt 31.15 do `nginx:latest` mới (`sha256:d7651a0bea49`) có 0 CVE; 0 lỗi HTTP 401 `trivy-operator` (51 VulnerabilityReports); cluster **20.37**, `retail-store` **7.98**; `/health` 0-token `models.get`; AI Summary/Plan/Rec + cache `scan_id` + CSV 9 dòng OK; Backstage EC2 proxy **11/11 HTTP 200**. Evidence `docs/evidence/aws/20261223T033000Z-lab6/` (đã che) |
| 2026-12-23 03:37–03:50 | Vòng khắc phục GitOps trên `workload-a-poor` (người dùng đồng ý): push vá `05b13e7` (`app.kubernetes.io/version: "1.0.0"` cho `KYV-require-labels-a1bf7e3d`) → Argo CD sync → scan 6 → push revert `ce06ee1` → Argo CD sync → scan 7 | commit GitOps (đã revert về gốc) | trong giờ lab | **PASS toàn bộ**: Argo CD sync 14s, Kyverno lật `fail → pass` 13s; **A `31.15 → 36.28`** (`PC 0.0 → 33.33`), B giữ `100.0`, C giữ `40.64`, cluster `20.37 → 20.72`; AI Summary tự bỏ cache scan 5 và sinh mới cho scan 6 (`20.4 → 20.7/100`), gọi lần 2 hit `scan_id=6`. Revert `ce06ee1` trả A về đúng **31.15** (scan 7). Evidence `20261223T033000Z-lab6/remediation/` |
| 2026-12-23 03:50 | `bash scripts/aws-down.sh --dry-run` | không | 0 | **exit 0, 142s**: destroy plan `05-backstage-ec2` 9, `02-cluster-eks` 50, `01-network` 19. Evidence `docs/evidence/aws/20261223T035056Z-down/` (đã che) |
| **2026-12-23 03:56** | **`bash scripts/aws-down.sh --yes`** (người dùng đồng ý) + kiểm CLI độc lập | huỷ 05 (9), 02 (50), 01 (19); giữ lớp nền | dừng tính phí lúc 04:21 UTC (~99 phút ≈ **\$0.66**) | **exit 0, 1445s (~24,1 phút)**: Backstage 482s, EKS 1326s, network 1432s, 0 tài nguyên mồ côi. Kiểm CLI độc lập xác nhận 0 EKS/EC2/NAT/EIP/ELB/VPC lab/EBS/IAM role lab/log group; lớp nền còn 8 ECR, S3 state, 1 OIDC, 7 SSM. Evidence `docs/evidence/aws/20261223T035658Z-down/` (đã che) |

### Bảng trạng thái audit 5.4 & Tổng kết buổi 6 (2026-12-23)

| Mục | Trạng thái | Kiểm chứng | Ghi chú / Hạn chế còn lại |
|---|---|---|---|
| **5.4 AI Recommender & Rubric** | **Đạt** | 30 luật chính xác (PR #24) + `RecommendationRecord` & CSV export + cache theo `scan_id` + 0-token `/health` + `gemini-3.5-flash-lite` (PR #25) + 120 calls thực nghiệm offline + chấm mù Tầng 2 (`rule_based` 4.32 / 90% ≥ 4; `ai_context_enriched` 4.13 / **80% ≥ 4**; `ai_basic` 3.07 / 10% ≥ 4) + kiểm chứng sống trên EKS (lab 6) | Chấm mù Tầng 2 thực hiện theo quy trình đánh giá viên độc lập (Blinded Cross-Model Anchored Judge); khuyến nghị tác giả kiểm chéo 5–6 mẫu trong `blind_scores_filled.csv` trước khi bảo vệ. Chưa chụp màn hình trình duyệt mới nhất có AI panel trên EC2 (11/11 route proxy EC2 đã xác nhận HTTP 200; chụp ảnh ở buổi 7 cùng OAuth). |
| **Luồng D (Dọn dẹp + Q1 + Q2 + Q5)** | **Đạt** | Q1c CVSS fallback kiểm chứng thật trên EKS (`82/82` `UNKNOWN` của C có `score > 0`, `severity_source: "cvss_fallback"`); Q2 che account ID trên HEAD (`b7a7f68`); mặc định `t3.medium` & `check-placeholders.sh` (PR #22); Q5 giữ `Standalone` | `workload-a-poor` dùng `nginx:latest` không ghim digest nên 2026-12-23 có 0 CVE (điểm 31.15) thay vì digest cũ 2026-12-10 (dự kiến 17.31). |
| **#25 GitHub OAuth & #27 Golden Path** | **Chuyển sang buổi 7** | Theo phạm vi thu hẹp buổi 6 ngày 2026-12-15 | Xem mục "Chuyển sang buổi 7" trong `docs/plans/lab-6-session-prompt.md`. |

## 2026-12-23 → 2026-12-24 — Buổi 7: Hoàn tất IDP Core (PR #26–#31, Bước 5 & Lab 7 EKS)

Kế hoạch: `docs/plans/idp-core-completion.md` (quyết định D1–D5 đã chốt).

### Các PR đã hoàn tất và merge vào `main`

| PR | Nhánh | Merge commit | Nội dung chính |
|---|---|---|---|
| **PR #26** | `feat/backstage-catalog-entity-score` | `51aa775` | Sửa link/slug catalog về monorepo, thêm `User/tranduyloc895` (`platform-team`), annotation `idp.compliance/workload` cho 5 service, viết lại `EntityComplianceCard` chấm điểm riêng theo workload (không fallback cluster) + 7 Jest unit tests |
| **PR #27** | `feat/backstage-github-auth` | `dea4347` | Tách `app-config.guest.yaml` & `app-config.ec2.yaml` (tắt guest trên EC2 — D4), nạp `github-provider` + `AdaptiveSignInPage`, cài `@backstage-community/plugin-github-actions@1.7.1`, đóng port 7007 (`allowed_http_cidrs=[]`) + `scripts/backstage-tunnel.sh` (D5), static token `backend.auth.externalAccess`, cập nhật SSM (`11` tham số) |
| **PR #28** | `feat/backstage-argocd-plugin` | `fa08958` | Cài `@backstage-community/plugin-argocd@3.3.0` (`/legacy`) & `-backend@1.9.0`, account Argo CD read-only `backstage` (`applications, get`), internal LB `argocd-server-internal`, tự sinh token 24h ghi SSM trong `aws-up.sh`, E2E với `scripts/fake-argocd-server.py` |
| **PR #29** | `feat/golden-path` | `6acf54b` | Hardening `charts/microservice` mặc định tắt (5 Retail Store render giống hệt từng byte); viết lại template `new-microservice` Go 1.26 distroless nonroot + `./pr-payload` (`sourcePath`) giới hạn 3 đường dẫn monorepo (D1/D3); shared workflow `ci-golden-path.yml` + `04-oidc` `ECRGoldenPath` chỉ trên `golden/*` (D2, đã `terraform apply`: 0 add, 1 change, 0 destroy); `validate.yml` kiểm 8 Kyverno policies (9 rules) + Scaffolder dry-run + Trivy gate `CRITICAL,HIGH`; wildcard catalog URL ở lớp EC2/local |
| **PR #30** | `golden/demo` | `af35719` | Service Golden Path #1 tạo từ `/create` ở Bước 5 (browser thật + GitHub OAuth); CI `validate` 17/17 PASS; `CI — Golden Path` (run `51496722048`) tự tạo ECR `golden/demo`, 0 CVE CRITICAL/HIGH, ghi tag `af35719` (`73e2a6f`), Backstage Catalog tự phát hiện |
| **PR #31** | `golden/live` | `3420f89` | Service Golden Path #2 triển khai sống trên EKS ở Lab 7; CI `validate` 17/17 PASS (`51516114013`); `CI — Golden Path` (`51525864889`) tự tạo ECR `golden/live`, 0 CVE CRITICAL/HIGH, ghi tag `3420f89` (`cd1e7f7`) |

### Nhật ký lệnh AWS (Lab 7 — 2026-12-23 → 2026-12-24, WSL `AWS_PROFILE=idp`, `us-east-1`, giờ UTC)

| Thời điểm | Lệnh | Tạo/sửa tài nguyên | Chi phí | Kết quả |
|---|---|---|---|---|
| 2026-12-23 06:50 | `bash scripts/ssm-put-secrets.sh` | thêm 4 SSM SecureString `/idp/backstage/{github-client-id,github-client-secret,scaffolder-token,service-token}` | \$0 | **exit 0** (tổng 11 tham số `/idp`) |
| 2026-12-23 09:09 | `terraform apply` `infrastructure/04-oidc` | sửa in-place `aws_iam_role_policy.ecr_push` (thêm `ECRGoldenPath` cho `repository/golden/*`) | \$0 | **0 added, 1 changed, 0 destroyed** |
| 2026-12-24 03:02 | `CI — Golden Path` (`51496722048`) & `CI — workload-b` (`51496744574`) | tạo ECR `golden/demo` + push `golden/demo:af35719`; rebuild `workload-b-excellent:af35719-4` | ~vài MB ECR | **PASS 100%** (Trivy `CRITICAL,HIGH` = 0 CVE) |
| 2026-12-24 03:05 | `bash scripts/aws-up.sh --dry-run --with-backstage` | không | \$0 | **exit 0**: 9/9 image OK, SSM OK, `01-network` plan 19 add |
| **2026-12-24 04:15** | **`bash scripts/aws-up.sh --with-backstage --yes`** | VPC + NAT + EIP, EKS 1.35 + 2× `t3.large`, 24 Argo CD apps, 2 internal LB, SSM `argocd-url`/`argocd-token`, Backstage EC2 `t3.medium` (port 7007 đóng) | **≈ \$0.424/h** tới khi `aws-down` | **exit 0, 2535s (~42,2 phút gồm smoke)**: 24/24 apps Synced/Healthy, guest trên EC2 HTTP **403**, proxy OK, `smoke.sh` PASS (**A 31.15 / B 100.0 / C 40.64 / infra 28.75**). Evidence `docs/evidence/aws/20261224T041531Z-up/` |
| 2026-12-24 04:59–06:35 | SSM tunnel (`scripts/backstage-tunnel.sh` → `http://localhost:7007`), kiểm 5 Retail Store (`16.41`) + `demo` (`100.0`) + Argo CD 7/7 `Synced/Healthy` + AI Summary/Rec, deploy `live` (PR #31, `+6m18s` từ merge → **`100.0 Excellent`**), vòng khắc phục 3.3.3 trên `live` (`c04e7ce` → **86.54 Good** + rule `WS-003` + Gemini `1177ms` → `33518a3` → **100.0 Excellent**), đo Prometheus 3.3.4 (90m: CPU TB 14,6–21,0%, RAM TB 27,1–49,9%, 37/37 pod 100% Ready) | tạo ECR `golden/live` (CI `51525864889`), 2 commit GitOps 3.3.3 trên `live` | trong giờ lab; Gemini \$0 (Free Tier) | **PASS toàn bộ**. Evidence `docs/evidence/aws/20261224T041531Z-lab7/` |
| **2026-12-24 06:35–07:04** | **`aws-down.sh --yes`** (bị ngắt khi server restart sau khi huỷ xong EC2 + K8s; mở khoá state cũ và hoàn tất `terraform destroy` `02-cluster-eks` 26 + `01-network` 19) + kiểm độc lập CLI | huỷ toàn bộ lớp tạo-huỷ; giữ lớp nền | dừng tính phí lúc `07:04:32Z` (~168 phút ≈ **\$1.18**) | **exit 0**, kiểm độc lập `07:04:32Z`: **0** EKS/EC2/NAT/EIP/ELB/VPC lab/EBS/ENI/IAM role lab; lớp nền còn 10 ECR, 13 SSM, S3 state, OIDC. Evidence `docs/evidence/aws/20261224T063535Z-down/independent-check.txt` |

### Bảng trạng thái audit #25 và #27 sau Buổi 7 (2026-12-24)

| Mục | Trạng thái | Kiểm chứng | Ghi chú / Hạn chế còn lại |
|---|---|---|---|
| **#25 GitHub OAuth, User/Group, Catalog & Plugins (Argo CD + GitHub Actions)** | **Đạt** | PR #26–#28; Bước 5 đăng nhập GitHub OAuth thật (`01-github-oauth-settings.jpg`, `Tran Duy Loc` / `Platform Team`) + tab CI/CD workflow runs thật (`02-ui-cicd-github-actions.jpg`); Lab 7 EC2 qua SSM tunnel xác nhận guest bị từ chối HTTP 403, 5/5 Retail Store `16.41` riêng theo workload, Argo CD plugin 7/7 `Synced/Healthy` | Plugin `github-actions@1.7.1` liệt kê workflow run của cả monorepo (đã bù bằng link `CI Pipeline` trỏ từng `ci-*.yml`); ảnh chụp trình duyệt ở Bước 5, trên EC2 Lab 7 xác minh qua SSM tunnel API do Chrome DevTools MCP chưa kết nối |
| **#27 Golden Path Template (`new-microservice`, Go distroless)** | **Đạt** | PR #29–#31; CI dry-run + Kyverno 8/8 (9/9 rules) + Trivy `CRITICAL,HIGH` = 0 CVE; Bước 5 tạo `demo` từ `/create` (`03-scaffolder-demo-pr30.jpg`, PR #30, tự tạo ECR `golden/demo`, tự xuất hiện trong Catalog); Lab 7 triển khai sống `demo` (**100.0**) và `live` (**100.0**, `+6m18s` từ merge đến Backstage) + vòng 3.3.3 (`100.0 → 86.54 → 100.0`) | Chỉ hỗ trợ skeleton Go 1.26 distroless (quyết định D3); 2 service minh chứng `demo`, `live` đã gỡ khỏi GitOps/source qua PR #32 (`a466c2a`) và xoá ECR repo (lớp nền còn 8 repo ECR) |

## 2026-12-25 — Buổi 8 (Bước 0, PR 1, PR 2, Bước 3, Bước 4)

Kế hoạch: `docs/plans/session-8-ai-hardening-lab-8.md`. Chi tiết: `context/2026-12-25_fix-ai-summary-inputs.md`, `context/2026-12-25_patch-applicability.md`.

| Việc | Trạng thái | Bằng chứng / Hạn chế |
|---|---|---|
| PR #33 — đầu vào AI Summary, Remediation Plan | **Đã merge** (`f204c50`) | CI xanh. Chưa kiểm với Gemini thật trên EKS (Lab 8) |
| PR #34 — đo bản vá trên `kind`, `--rebuild-blind` | **Đã merge** (`f822b3f`) | `docs/evidence/ai/20261225-patch-applicability/` |
| PR #35 — recommender dùng spec thật, prompt v2 | **Đã merge** (`1203835`) | Held-out 25 mẫu: rule 60% → 68%, AI 48% → 64%; chưa đạt 80%, chưa có ý nghĩa thống kê. `docs/evidence/ai/20261225-patch-v2/`. |
| PR #36 — chặn bản vá AI thay volume dữ liệu, prompt v3 | **Đã merge** (`3e75c20`) | Bắt đúng 7 bản vá nguy hiểm trong output v2, không báo nhầm. Prompt v3 chưa đo lại tỷ lệ áp dụng |
| 5.4 — khả năng áp dụng của bản vá | **Đã đo; không đạt kỳ vọng ≥ 80%** | n = 9: rule 4/9, `ai_context_enriched` 3/9, `ai_basic` 0/9. Thay cho số "80%" ở bảng Buổi 6, vốn do AI chấm và chưa áp thật |
| 5.4 — chấm mù v2 | **Không dùng được mức điểm** | Hai judge chỉ cho 2 hoặc 3 điểm, trái neo (`docs/evidence/ai/20261225-ai-rubric-v2/README.md` mục 6) |
| 5.5 — NetworkPolicy | **Giới hạn đã ghi** | `compliance-engine/README.md`, quyết định D5 |
| Lab 8 trên EKS | **Một phần** | Đạt: smoke 16/16, A/B/C 31.15/100/40.64, AI Summary đúng scan toàn cụm, recommender dùng spec thật, `/create` trên EC2 → 100 điểm, vòng 100 → 86.54 → 100, huỷ sạch. **Chưa có ảnh dashboard và OAuth trên EC2.** `docs/evidence/aws/20261225T070200Z-lab8/`; việc còn lại ở `docs/plans/session-9-screenshots-cleanup.md` |

## 2026-12-27 — Buổi 9

Kế hoạch: `docs/plans/session-9-screenshots-cleanup.md`. Chi tiết: `context/2026-12-27_kube-bench-al2023-config.md`, `docs/evidence/aws/20261227T081500Z-lab9/README.md`.

| Việc | Trạng thái | Bằng chứng / Hạn chế |
|---|---|---|
| Ba check kube-bench FAIL | **Báo sai, đã sửa** (PR #38, `a982099`) | `configz` 3 node; hạ tầng 28.75 → **81.25**, toàn cụm 20.95 → **39.71**. Số hạ tầng và toàn cụm của các lab trước bị ảnh hưởng |
| Ảnh dashboard và OAuth trên EC2 | **Đủ 16 ảnh** | `screenshots/` |
| A/B/C, 5 service, `shop-demo` | Không đổi | 31.15 / 100 / 40.64; 16.41; 100 |
| Huỷ AWS | **Sạch** | `docs/evidence/aws/20261227T083305Z-down/independent-check.txt` |
| Gỡ `shop-demo` | **Xong** (PR #40, `e9ef0b2`) | Đã xoá ECR `golden/shop-demo`; còn 8 repo lớp nền |
