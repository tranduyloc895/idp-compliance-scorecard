# SETUP — IDP Compliance Scorecard

Runbook xoay quanh script. Hạ tầng có hai lớp:

| Lớp | Gồm | Vòng đời | Script |
|---|---|---|---|
| **Nền** | S3 state bucket, ECR (8 repo + `golden/*` do CI tạo), GitHub OIDC + IAM role CI (`retail-store/*` + `golden/*`), SSM Parameter Store | tạo một lần, **không** destroy | `scripts/aws-foundation-up.sh` |
| **Tạo-huỷ** | VPC + NAT, EKS + node group, Argo CD + root app, 2 internal LB (`compliance-engine`, `argocd-server`), (tuỳ chọn) Backstage EC2 | mỗi buổi lab | `scripts/aws-up.sh` / `scripts/aws-down.sh` |

> Trạng thái: đã kiểm chứng trọn vẹn trên AWS thật qua 7 buổi lab (2026-11-16 → 2026-12-24), bao gồm IDP Core (GitHub OAuth, Argo CD/GitHub Actions plugins, Golden Path Go distroless), Compliance Scorecard (P2 + Q1c CVSS fallback + vòng khắc phục 3.3.3), AI Recommender (Gemini) và giám sát Prometheus (3.3.4). Danh sách lệch gốc: `docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md`. Tiến độ: `context/2026-11-15_testable-rebuild-progress.md`.

## 1. Prerequisites

### Máy dev (Windows, chỉ chạy lệnh nhẹ)
Tool ở `C:\tools\*`. Không cài kubectl/helm/kind trên máy.

| Tool | Version | Kiểm tra |
|---|---|---|
| Git Bash | 2.56 | `git --version` |
| Python | 3.12 | `py -3.12 --version` |
| Node | 20.18.0 | `/c/tools/node/node --version` |
| terraform | 1.11.4 | `/c/tools/terraform/terraform version` |
| tflint | 0.53.0 | `/c/tools/tflint/tflint --version` |
| gh | 2.62.0 | `/c/tools/gh/bin/gh --version` |
| aws-cli | 2.22.0 | `/c/tools/awscli/Amazon/AWSCLIV2/aws --version` |
| WSL Ubuntu-22.04 | terraform 1.11.4 + tflint 0.53.0 trong `~/tools/bin` | `wsl -d Ubuntu-22.04 -- ~/tools/bin/terraform version` |

Windows Application Control chặn `terraform-provider-*.exe`, nên `terraform validate`/`tflint` trên máy chạy trong WSL (script tự gọi).

Lần đầu:

```bash
cd compliance-engine && py -3.12 -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"
```

```bash
cd backstage/plugins/compliance-scorecard && npm ci --ignore-scripts --legacy-peer-deps
```

### Nơi chạy script AWS
AWS CloudShell (us-east-1) hoặc một máy Linux có aws-cli v2. Script cần terraform và kubectl. Trong CloudShell:

```bash
git clone https://github.com/tranduyloc895/idp-compliance-scorecard.git && cd idp-compliance-scorecard
```

```bash
bash scripts/cloudshell-tools.sh && export PATH=$HOME/bin:$PATH
```

Nếu không có kubectl mà có Docker, script chạy kubectl qua image `alpine/k8s:1.35.0`.

## 2. Kiểm tra trước khi tốn tiền

```bash
bash scripts/validate-local.sh
```

Gồm: chặn placeholder/account ID/region sai, YAML, cú pháp shell + LF, terraform fmt/validate/tflint (WSL), pytest, tsc. Lần chạy gần nhất trên máy: PASS, khoảng 32 giây.

CI (`.github/workflows/validate.yml`) chạy thêm phần nặng: helm/kustomize/kubeconform có CRD schema, render chart upstream, `kyverno test` 8 policy × workload A/B/C, kiểm image tag tồn tại, `docker build` 6 image, `engine-smoke` (docker compose + fixture + contract-check). Đọc kết quả:

```bash
gh run list --branch feat/testable-rebuild --limit 5
```

```bash
gh run view <run-id> --log-failed
```

Artifact `engine-smoke-evidence` và `rendered-manifests` tải ở trang run.

## 3. Lớp nền (một lần)

```bash
bash scripts/aws-foundation-up.sh --dry-run
```

```bash
bash scripts/aws-foundation-up.sh
```

Script làm theo thứ tự: `00-bootstrap` (bucket `idp-tfstate-<account>-us-east-1`, state local, tự import nếu bucket đã có) → `03-ecr` → `04-oidc` (tự tắt tạo OIDC provider nếu account đã có) → `ssm-put-secrets.sh`.

Secret: copy `scripts/secrets.env.example` thành `scripts/secrets.env` (git ignore) nếu muốn tự đặt giá trị. Để trống thì mật khẩu tự sinh. `GEMINI_API_KEY` và `TELEGRAM_BOT_TOKEN` là tuỳ chọn. Tham số lưu ở `/idp/...` dạng SecureString. Ghi đè bằng `--overwrite`.

Sau đó làm tay một lần:
1. GitHub → Settings → Secrets → Actions: `AWS_ROLE_ARN` = output `role_arn` mà script in ra. `GITOPS_TOKEN` là tuỳ chọn; nếu không đặt, CI dùng `GITHUB_TOKEN` và cần Workflow permissions = Read and write.
2. Chạy workflow **build-all** trên nhánh Argo CD theo dõi (`main`). CI ghi registry vào `idp-gitops/apps/image-registry.yaml` và tag vào `apps/<svc>/values.yaml` cùng `compliance/compliance-engine/kustomization.yaml`. Đây là các file "MANAGED BY CI".
   Trivy gate (CRITICAL có bản sửa) chỉ **chặn** `compliance-engine`. 5 service Retail Store chạy report-only (`trivy_gate: false`): vẫn quét và upload SARIF (tab Security), nhưng image vẫn được push. Lý do: code mẫu upstream dùng Spring Boot 3.5 / Spring Framework 6.2, các CVE CRITICAL của Spring chỉ có bản sửa ở 7.x (cần Spring Boot 4). Các CVE này được Trivy Operator phát hiện trong cluster và trở thành dữ liệu cho miền Supply Chain của scorecard.

## 4. Vòng lab

```bash
bash scripts/aws-up.sh --dry-run
```

```bash
bash scripts/aws-up.sh
```

1. **Preflight:** có state bucket và ECR; registry trong GitOps khớp account; mọi tag có trong ECR. Fail thì dừng trước khi tạo tài nguyên tốn tiền.
2. `01-network` → `02-cluster-eks` (EKS 1.35, Argo CD, root Application).
3. `k8s-secrets.sh`: tạo Secret từ SSM.
4. Chờ mọi Argo CD Application Synced/Healthy.
5. Ghi DNS internal LB của engine vào SSM `/idp/backstage/compliance-engine-url`.
6. `smoke.sh`. PASS cần: mọi app Synced/Healthy; có PolicyReport, VulnerabilityReport (≥ 3 trong `compliance-test`) và kube-bench; scan `valid` với cả ba nguồn; A/B/C mỗi workload có điểm `valid`; thứ hạng A < C < B; **ngưỡng A < 60, B ≥ 90** (phương án P2, chốt 2026-12-10). B chỉ đạt ngưỡng khi Trivy quét được image tự build của nó trên ECR (xem Troubleshooting, dòng ECR 401).
7. In lệnh port-forward.

`--skip-smoke` để bỏ bước smoke. `--with-backstage` dựng thêm EC2 Backstage (mục dưới).

### Backstage trên EC2 (`--with-backstage`)

Cấu hình hiện hành (từ Buổi 7 / Lab 7 ngày 2026-12-24, các quyết định D1–D5 trong `docs/plans/idp-core-completion.md`): Backstage trên EC2 chạy lớp cấu hình production `app-config.ec2.yaml` (**bắt buộc GitHub OAuth, tắt guest** — D4), **không mở port 7007 ra Internet** (`allowed_http_cidrs=[]`), truy cập từ máy dev qua **AWS SSM port-forwarding tunnel** (`http://localhost:7007` — D5). Image Backstage do `CI — backstage` build khi `backstage/**` đổi trên `main`, qua Trivy gate rồi push lên ECR `retail-store/backstage`; EC2 chỉ pull.

Chuẩn bị một lần (xem chi tiết tại [`backstage/scripts/setup-oauth.md`](../backstage/scripts/setup-oauth.md)):
1. Tạo GitHub OAuth App với homepage `http://localhost:7007`, callback `http://localhost:7007/api/auth/github/handler/frame` và Fine-grained PAT chỉ cho monorepo (`Contents` + `Pull requests` Read/Write, **không** cấp `Workflows`).
2. Điền `GITHUB_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_SECRET`, `GITHUB_SCAFFOLDER_TOKEN` vào `scripts/secrets.env` (git ignore) rồi chạy `bash scripts/ssm-put-secrets.sh` (tự sinh thêm `/idp/backstage/service-token`).
3. Cài `session-manager-plugin` trong WSL (`~/tools/bin`) để mở SSM tunnel.

```bash
bash scripts/aws-up.sh --dry-run --with-backstage
```

```bash
bash scripts/aws-up.sh --yes --with-backstage
```

- **Preflight:** kiểm mọi image trong ECR (5 Retail Store, `compliance-engine`, `workload-b-excellent`, mọi service Golden Path dưới `idp-gitops/golden/*/values.yaml` với prefix `golden/*`, và `retail-store/backstage`), kiểm đủ các tham số SSM bắt buộc (`backstage/github-client-id`, `github-client-secret`, `service-token`, tuỳ chọn `scaffolder-token`), và khoá `TF_VAR_allowed_http_cidrs="[]"`, `TF_VAR_backstage_base_url="http://localhost:7007"`.
- **Dry-run** dừng sau `01-network` khi lớp tạo-huỷ chưa dựng, nên không plan được `02-cluster-eks` và `05-backstage-ec2`.
- **Sau khi mọi app Argo CD Healthy:** script ghi URL 2 internal LB (`compliance-engine-internal:8000` và `argocd-server-internal`) vào SSM, sinh API token read-only hạn 24h cho account Argo CD `backstage` (`applications, get`) lưu vào SSM SecureString `/idp/backstage/argocd-token`, apply `05-backstage-ec2`, rồi kiểm qua **SSM Run Command** (vì port 7007 đóng): readiness 200, `/api/auth/guest/refresh` bị từ chối (HTTP 403), và proxy → engine bằng static token `backend.auth.externalAccess`.
- **Userdata trên EC2:** swap 2 GB, Docker và compose, `amazon-ssm-agent`, login ECR, pull image, đọc các tham số SSM vào `/opt/backstage/.env` (thiếu tham số bắt buộc thì dừng rõ ràng, không quay về guest), `docker compose up` bind `127.0.0.1:7007:7007` với `BACKSTAGE_AUTH_CONFIG=app-config.ec2.yaml` và `app-config.argocd.yaml`. Thời gian từ lúc apply EC2 tới ready ≈ 2–2,5 phút.
- **Loại instance:** `aws-up.sh` đặt mặc định `TF_VAR_instance_type=t3.medium` (đã kiểm chứng qua lab 4–7).

Mở SSM tunnel từ WSL rồi truy cập **`http://localhost:7007`** trên trình duyệt (đăng nhập bằng GitHub OAuth, chỉ User trong `backstage/catalog/org.yaml` như `tranduyloc895` mới được phép):

```bash
AWS_PROFILE=idp bash scripts/backstage-tunnel.sh
```

- **Điểm cluster cần một scan toàn cluster.** `smoke.sh` chỉ scan namespace `compliance-test`. CronJob của engine scan toàn cluster 30 phút một lần (phút 00 và 30); muốn có ngay thì bấm **Scan Now** trên `/compliance`.
- **Golden Path (`new-microservice`):** tạo service Go 1.26 distroless nonroot từ `/create` → mở 1 PR duy nhất trong monorepo (`idp-microservices/golden/<name>/`, `idp-gitops/golden/<name>/values.yaml`, `idp-gitops/argocd/golden-<name>-application.yml`, namespace `golden-path`) → PR tự kiểm 8 policy Kyverno + Helm/kubeconform + ngân sách CPU 85% → merge sẽ kích hoạt `.github/workflows/ci-golden-path.yml` (tự tạo ECR repo `golden/<name>`, `go test`, Trivy gate `CRITICAL,HIGH`, push ECR, ghi tag GitOps) → Argo CD sync và Backstage Catalog tự phát hiện qua wildcard URL `idp-microservices/golden/*/catalog-info.yaml`.

Đổi image trên EC2 đang chạy, sau khi `CI — backstage` push tag mới (không tạo lại EC2):

```bash
AWS_PROFILE=idp bash backstage/scripts/deploy.sh <tag>
```

Script gửi lệnh qua SSM Run Command, vì EC2 không có SSH key. Xem log trên EC2 bằng SSM Session Manager (`/var/log/userdata.log`, `docker compose logs` trong `/opt/backstage`), hoặc từ máy ngoài:

```bash
aws ec2 get-console-output --instance-id <instance-id> --latest --query Output --output text
```

Chạy lại `aws-up.sh --yes --with-backstage` với tag hoặc AMI khác sẽ **thay** EC2 (`user_data_replace_on_change`); callback OAuth dùng `http://localhost:7007` qua SSM tunnel nên không phụ thuộc Elastic IP.

### Truy cập các dịch vụ trong cluster

Từ CloudShell hoặc máy có kubectl:

```bash
kubectl -n argocd port-forward svc/argocd-server 8080:80
```

```bash
kubectl -n compliance port-forward svc/compliance-engine 8000:8000
```

```bash
kubectl -n retail-store port-forward svc/ui 8081:80
```

Gọi scan thủ công. Phải có body (audit #15):

```bash
curl -X POST http://localhost:8000/api/v1/scans -H 'Content-Type: application/json' -d '{"namespace":"compliance-test"}'
```

Rồi poll `GET /api/v1/scans/<id>` tới `completed`.

**Kết thúc buổi lab, luôn chạy:**

```bash
bash scripts/aws-down.sh
```

Thứ tự: xoá root Application (cascade) → xoá Service LoadBalancer và PVC, chờ PV hết → destroy `05` → `02` → `01` → kiểm ELB/ENI/EBS/NAT/EIP mồ côi. Không đụng lớp nền.

Evidence mỗi lần chạy nằm trong `docs/evidence/aws/<timestamp>-<up|smoke|down>/` (timings, response API, image digest).

## 5. Khi bị dừng giữa chừng

1. Xem còn gì: `bash scripts/aws-down.sh --dry-run`. Lệnh này liệt kê Application/LB/PVC, chạy `plan -destroy` từng module và kiểm tài nguyên mồ côi.
2. Chạy lại `bash scripts/aws-down.sh`. Script idempotent và bỏ qua module không có state.
3. Kiểm AWS Console (us-east-1): EC2 → Load Balancers, Volumes (status *available*), Network Interfaces, Elastic IPs; VPC → NAT Gateways; EKS → Clusters.
4. Nếu `terraform destroy 01-network` kẹt ở subnet/IGW: thường còn ELB hoặc ENI do Kubernetes tạo. Xoá tay theo `orphans-*.txt` rồi chạy lại.

## 6. Troubleshooting

Chỉ ghi các lỗi **đã gặp thật** trong quá trình làm. Lỗi trên AWS bổ sung dần từ các buổi lab. Lab 1 (2026-11-16): up tới secret ~21 phút, down ~32 phút. Lab 2 (2026-12-02): up tới secret ~22 phút (network 3m, EKS 20,5m, secret 1m), Argo CD 21/22 app Synced sau ~8 phút; down **18,4 phút** (xoá app 3m, destroy EKS 13,5m, network 1,5m). Lab 3 (2026-12-04): up tới secret ~27 phút (network 9,6m, EKS 16,5m, secret 1m), **22/22 app Synced/Healthy** sau ~7,5 phút; down **31 phút** (xoá app 7m vì namespace `monitoring` chờ PVC của StatefulSet, destroy EKS 22m, network 1,5m). Thời gian tạo và huỷ dao động khá nhiều giữa các buổi.

| Triệu chứng | Nguyên nhân | Cách xử lý |
|---|---|---|
| `terraform validate` báo *An Application Control policy has blocked this file* | Windows chặn provider `.exe` | Dùng `scripts/validate-local.sh` (tự chạy qua WSL) |
| `wsl.exe ... bash -c "export PATH=$HOME..."` lỗi cú pháp | `wsl.exe` tự expand `$VAR` của Windows | Gọi thẳng file script: `wsl.exe -d Ubuntu-22.04 -- bash /mnt/c/.../scripts/terraform-validate.sh` |
| Đường dẫn `/mnt/c/...` bị đổi thành `C:/tools/git-bash/...` | MSYS path conversion | `MSYS_NO_PATHCONV=1` |
| `pip install -e .[dev]` lỗi `setuptools.backends.legacy` | build-backend sai (#13) | Đã sửa: `setuptools.build_meta` |
| `tsc`: `Property 'gap' does not exist on type BoxProps` | MUI v4 `Box` không có prop `gap` | Đã sửa: `style={{ gap: 8 }}` |
| Script bash lỗi `$'\r'` trên Linux | CRLF từ Windows | `.gitattributes` ép LF; validate-local kiểm CRLF |
| CI build (`ci-*`, `build-all`) fail ở *Set up job*: `Unable to resolve action aquasecurity/trivy-action@0.28.0` | Tag không có tiền tố `v` của trivy-action đã bị xoá; toàn bộ tag được tạo lại ngày 2026-03-20 | Pin theo commit SHA: `aquasecurity/trivy-action@ed142fd… # v0.36.0` (`_build-push.yml`, template skeleton) |
| `validate-local.sh`: `[03-ecr] init` báo *No valid credential sources found* sau khi đã chạy `aws-foundation-up` | `.terraform/` của module đã init backend S3; `init -backend=false` vẫn đọc backend đó | `terraform-validate.sh` dùng `TF_DATA_DIR` riêng trong `/tmp/tf-validate/<module>` |
| CI: `Could not assume role with OIDC: Not authorized to perform sts:AssumeRoleWithWebIdentity` | Repo bật *immutable subject*: `sub` = `repo:<owner>@<owner_id>/<repo>@<repo_id>:...`, không khớp pattern `repo:<owner>/<repo>:*` | `04-oidc` chấp nhận cả hai dạng (`github_owner_id`, `github_repo_id`); kiểm bằng `gh api repos/<owner>/<repo>/actions/oidc/customization/sub` |
| `build-all`: 5 job Retail Store fail ở bước Trivy (`Total: 9–10 (CRITICAL)`), không push image | Trivy v0.70.0 (trivy-action v0.36.0) phát hiện CVE CRITICAL trong netty/tomcat/spring 6.2/thymeleaf, grpc-go, gói npm | Retail Store dùng `trivy_gate: false` (report-only); `compliance-engine` vẫn bị gate |
| CI `update GitOps`: `remote: Permission to <repo>.git denied to github-actions[bot]` (403) ngay lần push đầu, dù token có `Contents: write` và job khác push được | Chưa rõ; gặp khi 6 workflow chạy đồng thời sau merge (2026-11-16), rerun thì hết | `gh run rerun <run-id> --failed` từng run một; nếu lặp lại, đặt secret `GITOPS_TOKEN` (PAT fine-grained, Contents: Read and write) |
| Argo CD app `Unknown`: `ComparisonError ... .status.terminatingReplicas: field not declared in schema` | Argo CD chart 5.51.4 (app v2.9) không biết trường Deployment status mới (K8s ≥ 1.33) | Đã sửa (2026-11-30): chart 10.11.7 (Argo CD v3.5.7) — **kiểm trên EKS 2026-12-02: không còn ComparisonError** |
| Pod `kyverno-clean-reports`, `kyverno-cleanup-*` `ImagePullBackOff`: `docker.io/bitnami/kubectl:1.28.5: not found` | Chart Kyverno 3.2.6 dùng image bitnami đã bị xoá | Đã sửa (2026-11-30): chart Kyverno 3.9.2 — kiểm trên EKS 2026-12-02: không còn ImagePullBackOff |
| Pod Pending `0/2 nodes are available: 2 Insufficient cpu` (loki, cart, catalog, ui) | Tổng CPU request vượt 2× t3.large dù CPU dùng thật thấp; cluster-autoscaler không scale | Đã sửa (2026-11-30): request cỡ lab — kiểm trên EKS 2026-12-02: request 3008m/3860m (78%), không pod Pending; CA log `No unschedulable pods` |
| `aws-down`: chờ xoá Application tới hết timeout 900s, rồi `application.argoproj.io/root patched` | `root` chờ child đang xoá, finalizer không kịp gỡ | Đã sửa (2026-11-30): tắt auto-sync + huỷ operation của root, xoá child trước, root timeout 120s (`ROOT_TIMEOUT`) |
| `aws-down` cảnh báo `NAT gateway: nat-...` trước khi destroy VPC | Bước kiểm trước destroy tính cả NAT do Terraform quản lý | Đã sửa (2026-11-30): trước destroy chỉ kiểm ELB/ENI/EBS do Kubernetes tạo. Lab 2: xoá 17 child app trong 2,5 phút, root 5 giây |
| `aws-up --dry-run` exit 1 ở `[02-cluster-eks]`: `Unsupported attribute ... "vpc_id"` | Sau `aws-down`, object state `01-network` vẫn còn trong S3 nhưng rỗng; `state_exists` chỉ kiểm object nên dry-run cố plan 02 | PR #10: `state_has_resources` (kiểm `resources` khác rỗng). Không ảnh hưởng `aws-up` thật (01 apply trước) |
| Argo CD `platform-kyverno` **OutOfSync** mãi (Healthy, sync Succeeded); `argocd app diff`: 11 CRD `policies.kyverno.io` lệch `labels: {}` | Subchart `kyverno-api` (chart Kyverno 3.9.2) render cả `labels:` lẫn `annotations:` thành `{}`. API server bỏ map rỗng, nhưng Argo CD (`ServerSideApply` → Server-Side Diff, mặc định từ 3.1) vẫn giữ field đó trong managedFields (`f:annotations: {}`). Đúng 11 CRD có map rỗng thì OutOfSync; CRD khác của chart Synced | `ignoreDifferences /metadata/labels` **không có tác dụng** với `ServerSideApply=true` (PR #8). PR #9: `kyverno-api.labels` (vẫn OutOfSync vì còn `annotations: {}`). **Đã sửa (PR #11):** `kyverno-api.annotations` có giá trị thật. `k8s-render-check.sh` fail nếu CRD Kyverno render ra map rỗng. **Kiểm trên EKS 2026-12-04:** Kyverno Synced lúc 05:21, giữ Synced qua các lần reconcile, 22/22 app Synced. Annotation `ServerSideDiff=true` chỉ để ghi tường minh. Dự phòng chưa dùng: `Replace=true` |
| Vòng E2E: sửa manifest workload xong, PolicyReport của Deployment/RS mới/Pod đều `pass`, nhưng scan vẫn ghi finding `fail` và điểm không đổi | Kubernetes giữ **ReplicaSet cũ** (0 replica, `revisionHistoryLimit`), Kyverno vẫn giữ report `fail` của nó. Engine quy RS về Deployment và `merge_duplicates()` giữ kết quả xấu nhất | **Đã sửa (PR #13, engine `28d3a8a`):** bỏ kết quả của ReplicaSet khi cùng `finding_id` đã có kết quả trên Deployment. Kiểm trên EKS 2026-12-04: scan 5, finding `pass`, A 8.72 → 16.79 |
| `GET /api/v1/findings/<finding_id>/recommendation` trả 422 `int_parsing` | Route nhận **id DB** (số nguyên), không nhận `finding_id` dạng `KYV-...` | Lấy `id` từ `GET /api/v1/findings?scan_id=...&workload=...`, rồi gọi `/findings/<id>/recommendation` |
| Argo CD `root` OutOfSync: `platform-kyverno` lệch `pre-delete-finalizer.argocd.argoproj.io(/cleanup)` | Argo CD 3.5 tự thêm finalizer cho app có hook PreDelete (chart Kyverno 3.9) | Đã sửa (PR #8): khai báo 2 finalizer trong manifest Application — `root` Synced |
| trivy-operator: scan job `Error` `unable to initialize fs cache: cache may be in use by another process: timeout`; container `publish` OOMKilled | Chế độ `Standalone`: pod nhiều container quét song song tranh lock cache/DB; giới hạn 500M | Chưa sửa. Không chặn A/B/C (1 container/pod, đủ 3 VulnerabilityReport), nhưng làm report của A/B/C đến chậm: lab 3 mất ~14 phút sau khi app Synced. Hướng: `trivy.mode: ClientServer` hoặc tăng memory scan job |
| `smoke.sh` FAIL `VulnerabilityReport >= 3 in compliance-test`; thẻ B hiện `SC — (missing)`, scan B `valid=False`, coverage 0.69 (2026-12-10) | trivy-operator chạy `Standalone` + `trivy image`: scan job tự kéo image từ registry nhưng không có credentials AWS. Log operator: `GET https://<account-id>.dkr.ecr.us-east-1.amazonaws.com/v2/.../manifests/...: unexpected status code 401 Unauthorized`. Mọi image ECR private đều không được quét: image tự build của B, 5 service Retail Store, engine, add-on EKS. Pod vẫn chạy vì kubelet dùng node role | **Đã sửa (PR #21):** IRSA role `AmazonEC2ContainerRegistryReadOnly` (`02-cluster-eks/irsa-trivy-operator.tf`); Terraform tạo namespace `trivy-system` và SA `trivy-operator` có annotation role; chart dùng `serviceAccount.create: false` và `trivyOperator.scanJobAutomountServiceAccountToken: true`. **Kiểm trên EKS 2026-12-10:** 0 lỗi 401, VulnerabilityReport toàn cluster 34 → 48, B có report (0 CVE), smoke PASS, B 100 `valid` |
| Apply PR #21 lên cluster đang chạy: `kubernetes_namespace_v1` tạo trùng namespace, rồi `Error: serviceaccounts "trivy-operator" already exists` | Namespace do Argo CD tạo (`CreateNamespace=true`), SA do chart Helm tạo trước khi Terraform quản lý | Chỉ cần với cluster dựng trước PR #21 (`aws-up` từ đầu thì Terraform tạo trước Argo CD). Thứ tự: `terraform import kubernetes_namespace_v1.trivy_system trivy-system` → merge PR để Argo CD prune SA của chart → `terraform apply` 02 → `kubectl -n trivy-system rollout restart deploy/trivy-operator`. Role IAM tạo được ngay ở lần apply đầu |
| `check-placeholders.sh` (validate) FAIL `AWS account ID ghi cứng` ở `experiments/workload-b-excellent/deployment.yaml` | `ci-workload-b.yml` ghi `<account-id>.dkr.ecr...` vào dòng image; file không có chữ `MANAGED BY CI` nên bị coi là account id ghi cứng. Commit của bot có `[skip ci]` nên `validate` trên `main` không bắt được | **Đã sửa (PR #21):** thêm ghi chú `MANAGED BY CI` vào khối comment của file |
| `aws-down` bước 1b chờ `platform-namespace` ~5 phút; namespace `monitoring` Terminating | PVC của StatefulSet (Prometheus, Alertmanager) không bị xoá cascade theo app | Tự hết: namespace xoá xong rồi script đi tiếp (lab 3: xoá app mất 7 phút) |
| `aws-up` lỗi ở `[02-cluster-eks]`: `helm_release.argocd`: `Kubernetes cluster unreachable: the server has asked for the client to provide credentials`; `kubernetes_service_account_v1.cluster_autoscaler`: `Unauthorized` | `data.aws_eks_cluster_auth` được đọc ngay đầu apply, token có hạn 15 phút. Ngày 2026-12-07 EKS mất 13m21s, node group 1m46s, cộng add-on, nên token hết hạn trước bước cài Argo CD | Chạy lại `aws-up` (cluster đã có, apply đọc token mới). **Đã sửa (PR #18):** provider `kubernetes` và `helm` lấy token bằng `exec` (`aws eks get-token`); kiểm bằng một lần apply thật cùng ngày. Cần aws-cli v2 trong PATH của máy chạy terraform |
| `aws-up` cảnh báo `Backstage proxy → engine lỗi` dù readiness 200 | Script kiểm `/scores` bằng `curl -f` trước khi `smoke.sh` chạy scan; engine trả 404 `No cluster-wide scores available` (đúng thiết kế, audit 5.3) | **Đã sửa (PR #18):** 404 có nội dung đó vẫn tính là tới được engine; mã khác mới cảnh báo, kèm HTTP code |
| Mở `http://<eip>:7007` thấy trang trắng; console: `Failed to load resource: net::ERR_SSL_PROTOCOL_ERROR` cho mọi file JS/CSS | CSP mặc định của Backstage (helmet) có `upgrade-insecure-requests`; EC2 chạy HTTP thuần nên trình duyệt đổi request sang `https://<eip>:7007`. Trình duyệt miễn cho `localhost`, nên CI e2e không lộ | **Đã sửa (PR #17):** `backend.csp.upgrade-insecure-requests: false` trong `app-config.production.yaml`; `backstage-e2e.sh` fail nếu header còn directive này |
| Trang trắng ngay sau khi bấm **Enter** (Guest); console: `TypeError: globalThis.crypto.randomUUID is not a function` | `http://<ip>:7007` không phải secure context nên trình duyệt không có `crypto.randomUUID`; client signals của Backstage gọi nó sau đăng nhập | **Đã sửa (PR #19):** polyfill trong `packages/app/src/insecureContextPolyfill.ts`; e2e gỡ `randomUUID` và `subtle` trước khi app tải để giả lập |
| Bấm một workload trên `/compliance`: bảng findings nhiều gấp N lần số trên card (2026-12-07: 105 dòng, card ghi 35) | `GET /findings` không có `scan_id` trả finding của mọi scan; CronJob của engine scan 30 phút một lần | **Đã sửa (PR #19):** plugin gửi `scan_id` của scan đang hiển thị điểm |
| `/compliance`: thẻ A/B/C hiện "no data", "coverage 0%", `WS — (error)`; thẻ cluster hiện "coverage 35%" (2026-12-07, scan tự động 05:00) | Collector Kyverno nhận `429 Too Many Requests` (`"storage is (re)initializing"`, `Retry-After: 1`) từ API server khi đọc `ClusterPolicyReport` và không thử lại. Engine ghi scan `valid=false` và không tính điểm (đúng theo audit 5.2) | Bấm **Scan Now**, hoặc chờ scan kế tiếp (30 phút). Log: `kubectl -n compliance logs deploy/compliance-engine \| grep -i kyverno`. **Đã sửa (PR #20):** collector thử lại khi gặp 429/503. **Kiểm chứng thật trên EKS (Lab 6, 2026-12-23):** scan 1 gặp 429, log `kyverno collector: API server returned 429, retry 1/3 in 1.0s` và tự hồi phục thành công (`valid=True`, `kyverno: ok`) |
| `backstage/scripts/deploy.sh <tag>`: `InvalidInstanceId ... Instances not in a valid state for account`; userdata log: `Unit file amazon-ssm-agent.service does not exist` | Filter AMI `al2023-ami-*-x86_64` khớp cả `al2023-ami-minimal-*`, `most_recent` chọn bản minimal, bản này không có SSM agent. Không có SSH key nên không vào được instance | **Đã sửa (PR #18):** filter `al2023-ami-2023.*-x86_64`, userdata cài `amazon-ssm-agent`. Chạy lại `aws-up.sh --yes --with-backstage` để thay EC2 (2 added, 2 destroyed; Elastic IP giữ nguyên) |

## 7. Chi phí (cấu hình thật trong Terraform, us-east-1)

Giá tham khảo theo bảng giá công khai, **chưa đối chiếu lại với giá hôm nay**. Kiểm lại bằng AWS Pricing Calculator trước khi báo cáo. Không gồm thuế và data transfer.

Thời gian tính tiền theo giờ thực tế (ước tính theo bảng dưới, chưa đối chiếu hoá đơn AWS):

| Buổi | Tính tiền từ → tới | Thời lượng | Ước tính |
|---|---|---|---|
| Lab 1 (2026-11-16) | 04:01 → 05:12 UTC | ~71 phút | ≈ $0.42 |
| Lab 2 (2026-12-02) | 02:04 → 03:55 UTC | ~111 phút | ≈ $0.65 |
| Lab 3 (2026-12-04) | 04:51 → 06:52 UTC | ~121 phút | ≈ $0.71 |
| Lab 4 (2026-12-07, có Backstage EC2 `t3.medium`) | 03:07 → 06:58 UTC | ~231 phút | ≈ $1.5 |
| Lab 5 (2026-12-10, có Backstage EC2 `t3.medium`) | 04:22 → 06:48 UTC | ~145 phút | ≈ $1.0 |
| Lab 6 (2026-12-23, có Backstage EC2 `t3.medium` + Gemini AI) | 02:42 → 04:21 UTC | ~99 phút | ≈ $0.66 |
| Lab 7 (2026-12-24, IDP Core đầy đủ: OAuth + SSM tunnel + 2 internal LB + Argo CD + Golden Path `demo`/`live` + 3.3.3 + 3.3.4) | 04:16 → 07:04 UTC | ~168 phút | ≈ $1.18 |
| Lab 8 (2026-12-25, recommender mới, `/create` trên EC2, vòng khắc phục trên `shop-demo`; chưa chụp ảnh) | 06:18 → 08:51 UTC | ~153 phút | ≈ $1.08 |
| Buổi 9 (2026-12-27, sửa kube-bench trên AL2023, chụp ảnh dashboard) | 07:29 → 08:53 UTC | ~84 phút | ≈ $0.59 |

Lab 7 (2026-12-24): `aws-up --yes --with-backstage` dựng trọn gói không lỗi trong **2535s (~42,2 phút gồm smoke)**: 24/24 Argo CD apps Synced/Healthy, 2 internal LB (`compliance-engine-internal` + `argocd-server-internal`), SSM `/idp/backstage/argocd-token` (account `backstage` read-only 24h), Backstage EC2 `t3.medium` (port 7007 đóng, guest trả HTTP 403), `smoke.sh` PASS (A 31.15 / B 100.0 / C 40.64 / infra 28.75). Golden Path `demo` đạt 100.0, `live` (PR #31) deploy lên EKS trong `+5m31s` sau merge, đạt **100.0 Excellent**, vòng khắc phục 3.3.3 `100.0 → 86.54 → 100.0`, đo Prometheus 3.3.4 (CPU TB 14,6–21,0%, RAM TB 27,1–49,9%, 37/37 pod 100% Ready). Huỷ sạch lúc `07:04:32Z`, 0 tài nguyên mồ côi (`docs/evidence/aws/20261224T063535Z-down/independent-check.txt`). Ước tính ≈ $1.18 (≈ $0.424/h × 2,8h).

Lab 4: `aws-up --yes --with-backstage` trên cluster đã có mất 1396 giây (gồm smoke); lần chạy từ đầu dừng ở phút 21 vì token EKS hết hạn (đã sửa, PR #18). `aws-down --yes` mất 1178 giây: Backstage EC2 252 giây, EKS thêm 841 giây, network thêm 71 giây.

Lab 5 (2026-12-10): `aws-up --yes --with-backstage` dựng từ đầu không lỗi token (PR #18 giữ được): network 180 giây, EKS tới 1323 giây, Argo CD Healthy tới 2012 giây, Backstage ready tới 2217 giây (~37 phút), sau đó smoke chờ VulnerabilityReport thêm ~21 phút. `aws-down --yes` mất 1215 giây: Backstage EC2 222 giây, EKS tới 1076 giây, network tới 1199 giây. Cụm lab chạy khoảng 2 giờ 25 phút (04:22–06:48 UTC), ước tính ~1 USD.

Lab 6 (2026-12-23): `aws-up --yes --with-backstage` (mặc định `t3.medium`, PR #22) dựng trọn gói không lỗi: preflight 38s, network 187s, EKS tới 1315s, secrets (7 tham số SSM gồm `gemini-api-key`) tới 1396s, 22/22 Argo CD apps Synced/Healthy tới 1811s, Backstage ready tới 2000s (~33,3 phút), `smoke.sh` PASS 15/15 tới 2871s (~47,9 phút). `aws-down --yes` mất 1445 giây (~24,1 phút): Backstage EC2 tới 482s, EKS tới 1326s, network tới 1432s, 0 tài nguyên mồ côi. Cụm chạy ~99 phút (02:42–04:21 UTC), ước tính ≈ $0.66 (Gemini API $0 trên Free Tier 15 RPM).

Cộng thêm: KMS key của mỗi lần dựng ($1/tháng, chờ xoá 7 ngày) và CloudWatch Logs ingest (nhỏ).

### Theo giờ (chỉ khi lớp tạo-huỷ đang chạy)

| Thành phần | Cấu hình (file) | Đơn giá ước tính | $/giờ |
|---|---|---|---|
| EKS control plane | 1 cluster, K8s 1.35, standard support (`02/variables.tf`) | $0.10/h | 0.100 |
| Worker node | 2 × t3.large ON_DEMAND (`node_desired_size=2`, max 3) | $0.0832/h/node | 0.166 |
| NAT Gateway | 1 (`single_nat_gateway=true`) | $0.045/h + $0.045/GB | 0.045 |
| Public IPv4 | EIP của NAT | $0.005/h | 0.005 |
| Internal Classic LB | 2 LB nội bộ: `compliance-engine-internal` + `argocd-server-internal` | ~$0.025/h/LB | 0.050 |
| EBS gp3 | 2×30 GB node + ~51 GB PVC (Prometheus 20, Loki 10, Grafana 5, MariaDB 5, Postgres 5, compliance 2, Alertmanager 2, DynamoDB-local 1, Redis 1) ≈ 111 GB | $0.08/GB-tháng | ~0.012 |
| CloudWatch Logs | control plane api/audit/authenticator, giữ 7 ngày | $0.50/GB ingest | biến đổi |
| KMS key | 1 key/cluster (xoá sau 7 ngày) | $1/tháng | ~0.001 |
| **Tổng (không Backstage)** | | | **≈ $0.375/giờ** (4 giờ lab ≈ $1.5) |
| + Backstage EC2 (`--with-backstage`) | t3.small (mặc định) + 20 GB gp3 + EIP | $0.0208 + ~0.002 + 0.005 | +0.028 |
| + Backstage EC2 với `TF_VAR_instance_type=t3.medium` (đã dùng 2026-12-07) | t3.medium + 20 GB gp3 + EIP | $0.0416 + ~0.002 + 0.005 | +0.049 |

Giảm chi phí: `TF_VAR_node_capacity_type=SPOT`; khi đó node t3.large thường còn khoảng 30–40% giá on-demand và có thể bị thu hồi. Hoặc dùng `TF_VAR_node_desired_size=1`, nhưng một node có thể không đủ cho monitoring stack. **Không** dùng K8s 1.31 hoặc các bản đã hết standard support: phí control plane extended support là $0.60/giờ.

### Gần 0 (lớp nền, giữ lại)

| Thành phần | Ước tính/tháng |
|---|---|
| S3 state (vài trăm KB, versioning, xoá version cũ sau 90 ngày) | < $0.01 |
| ECR: 6 repo, giữ 10 image/repo (Java khoảng 300 MB/image) | $0.2–1.8 ($0.10/GB) |
| SSM Parameter Store standard + SecureString (key `aws/ssm`) | $0 |
| IAM role, OIDC provider | $0 |

## 8. Cấu trúc liên quan

```
infrastructure/00-bootstrap   S3 state (state local)            — nền
infrastructure/03-ecr         6 repo ECR                         — nền
infrastructure/04-oidc        GitHub OIDC + role CI              — nền
infrastructure/01-network     VPC, NAT                           — tạo-huỷ
infrastructure/02-cluster-eks EKS, IRSA, Argo CD + root app      — tạo-huỷ
infrastructure/05-backstage-ec2  Backstage host (tuỳ chọn)       — tạo-huỷ
idp-gitops/argocd             Application (wave -10 → 15)
scripts/                      validate-local, aws-*, smoke, k8s-secrets, ssm-put-secrets
```
