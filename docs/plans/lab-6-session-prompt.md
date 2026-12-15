# Prompt buổi 6 — AI recommender, dọn dẹp và một lab EKS (lập 2026-12-10, thu hẹp 2026-12-15)

> **Thu hẹp 2026-12-15:** luồng B (OAuth #25) và C (Golden Path #27) chuyển sang buổi 7; cả buổi làm trong một session, không tách session/worktree.

> **Phần 1 xong 2026-12-15** (luồng D, Q1, Q2, Q5). Làm tiếp bằng `docs/plans/lab-6-session-2-prompt.md`.

Buổi này gom phần code AI + dọn dẹp và **chỉ dựng lab EKS một lần**:
- Phần code làm trước, không tốn tiền AWS.
- Lab cuối buổi kiểm mọi thứ cùng lúc.

Chi phí lab ước tính khoảng 0,40 USD/giờ, tức 1,5–2 USD cho 3–4 giờ.

## Việc người dùng chuẩn bị trước buổi (Claude không làm được những bước này)
Claude không được nhập API key, token hay secret vào bất kỳ đâu. Bạn tự chạy các bước sau và chỉ báo "đã xong":

1. **Gemini API key** (cho nhánh AI): *chưa có (2026-12-15); người dùng thêm trước khi chạy rubric — phần code làm trước.*
   - Ghi `GEMINI_API_KEY=<key>` vào `scripts/secrets.env`. File này bị git ignore; dùng file thay cho biến trên dòng lệnh để key không nằm trong shell history.
   - Trong WSL chạy `bash scripts/ssm-put-secrets.sh`. Tham số đã có được giữ nguyên, chỉ thêm tham số mới.
   - Kết quả: SSM có `/idp/compliance/gemini-api-key`, và `k8s-secrets.sh` tự đưa key vào Secret của engine. Hiện SSM chỉ có 6 tham số, chưa có key này.

---

Bắt đầu buổi 6 của dự án IDP Compliance Scorecard: nhánh AI (audit 5.4), dọn dẹp (luồng D) và điều tra Q1/Q2/Q5, cùng một lab EKS kiểm tất cả (OAuth #25 và Golden Path #27 chuyển sang buổi 7). Quy tắc trong `CLAUDE.md` và các prompt trước trong `docs/plans/` vẫn giữ hiệu lực.

## Nắm context trước khi làm gì (bắt buộc, theo thứ tự)
1. `CLAUDE.md`.
2. Phần "2026-12-10" cuối file `context/2026-11-15_testable-rebuild-progress.md`: nhật ký lệnh, bảng DoD buổi trước, bảng trạng thái #22–#27.
3. `context/2026-12-10_trivy-ecr-irsa.md`: mục "Ghi chú / Vấn đề còn lại".
4. `docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md`: mục 4C (#22–#27), 5.4, 7. Chỉ đọc, **không sửa file audit**.
5. Code liên quan, qua `graphify query` trước khi grep:
   - Engine: `compliance-engine/app/recommender/{rules.py,ai_recommender.py,prompts.py,templates/}`, `app/api/routes/{recommendations*,ai_analysis.py,health.py}`, `app/models/{recommendation.py,ai_summary.py,finding.py}`.
   - Backstage: `backstage/app-config*.yaml`, `backstage/packages/backend/src/index.ts`, `backstage/catalog/`, `backstage/templates/new-microservice/`.
6. Chạy `git status`, `gh pr list --state all --limit 5`, `gh run list --limit 5`.
7. Hỏi tôi đã làm xong mục nào trong phần "Việc người dùng chuẩn bị".

Sau khi đọc: tóm tắt trong 5–8 dòng, rồi **hỏi tôi các quyết định ở mục Q** trước khi sửa code liên quan. Chưa chạy lệnh AWS nào tạo hay đổi tài nguyên trước khi tôi xác nhận.

## Quyết định đã chốt (2026-12-15)
- **Q1. CVE mức `UNKNOWN`:** giữ công thức P2 hiện tại; chọn phương án **(c)** — suy severity theo `score` (CVSS v3) trong `TrivyCollector` khi `severity == "UNKNOWN"` và `score > 0` (`context/2026-12-15_trivy-cvss-severity-fallback.md`).
  - Dữ kiện: cùng 7 CVE của `nginx:latest` (13 finding, vì một số CVE glibc xuất hiện ở 2 gói), Trivy 0.70.0 trong CI chấm 2 High + 5 Medium, còn trivy-operator (Trivy 0.76.1) trả `UNKNOWN` hết nên 3 check P2 của A PASS và SC của A = 75.
  - Điều tra (2026-12-15, `context/2026-12-15_trivy-unknown-severity.md`): lệch phiên bản Trivy (`0.70.0` vs `0.76.1`) **không phải nguyên nhân** (cả hai cùng cho 2 High + 5 Medium trên cùng DB); nguyên nhân là lỗi chuyển đổi trong `trivy-operator` (`pkg/vulnerabilityreport/io.go#L154`, upstream `#3022`, `#3147`) khi `SeveritySource` rỗng. Collector fallback sang `score` (CVSS v3), ghi `severity_source` (`trivy` / `cvss_fallback`), và cảnh báo nếu CVE `UNKNOWN` có bản sửa nhưng thiếu `score`. Điểm dự kiến: A = **17.31** Poor (`SC = 30`), B = **100** Excellent, C = **40.64** Poor.
- **Q2. Account id trong các file đã commit:** chọn (a) — che trong HEAD bằng một commit, trừ 3 file GitOps cần account id (`idp-gitops/experiments/workload-b-excellent/deployment.yaml`, `idp-gitops/apps/image-registry.yaml`, `idp-gitops/compliance/compliance-engine/kustomization.yaml`). Không viết lại lịch sử.
- **Q3, Q4, Q6:** chuyển sang buổi 7.
- **Q5. trivy-operator `Standalone` → `ClientServer`?** Giữ `Standalone`.

## Luồng code (làm trước lab; không tốn tiền AWS)
Làm tuần tự trong session chính: D nhỏ trước, rồi A. Mỗi luồng một PR; hỏi trước khi merge; xoá branch sau merge.

### Luồng A — Nhánh AI (audit 5.4), branch `feat/ai-recommender`
DoD:
1. **≥ 20 rule** (hiện 15), mỗi rule có template riêng đúng control, không dùng chung `security-context-full.yaml` cho anonymous-auth/kubelet/service account. Phủ các policy Kyverno, 3 check Trivy (P2) và các check kube-bench hay FAIL trong evidence. Mỗi rule có test.
2. **Template render theo workload thật:** tên resource, container, image, namespace lấy từ finding (`raw_metadata`). Có test render cho A/B/C từ fixture `real_abc_20261207`.
3. **Lưu `RecommendationRecord`** cho mỗi lần gọi rule hoặc AI: `latency_ms`, `model`, **token vào/ra**, ước tính chi phí, `scan_id`, `finding_id`, nguồn (rule hay ai). Thêm endpoint hoặc truy vấn xuất CSV phục vụ thực nghiệm.
4. **Cache AI summary theo `scan_id`** (không dùng key `latest`); scan mới thì key mới.
5. **Health không gọi generation thật:** chỉ kiểm cấu hình hoặc list model; không lẫn traffic probe với traffic thực nghiệm.
6. **Rubric đánh giá:** file `docs/experiments/ai-rubric.md` gồm tiêu chí accuracy, applicability, specificity (thang 1–5) và bộ khoảng 20 finding mẫu lấy từ evidence thật. Script chạy offline gọi Gemini bằng key trong biến môi trường (tôi tự đặt) và xuất bảng kết quả.
7. CIS reference: thống nhất cách đánh số giữa prompt và rule; ghi nguồn và phiên bản CIS dùng.
8. Contract API: nếu đổi route, sửa cả plugin và chạy `yarn contract:build` + `scripts/contract-check.mjs`.

### Luồng D — Dọn dẹp nhỏ (session chính)
- Điều tra Q1 trên CI, cộng bản sửa sau khi người dùng chốt phương án.
- Che account id trong HEAD theo Q2.
- `scripts/aws-up.sh`: `TF_VAR_instance_type=t3.medium` cho Backstage đưa thành mặc định có ghi chú, cập nhật `docs/SETUP.md`.
- Commit bot `[skip ci]` làm `validate` không chạy trên file do CI ghi (đã gặp ở B). Thêm bước `check-placeholders.sh` ngay trong job ghi GitOps của các workflow CI.

## Lab EKS (một lần, sau khi các PR cần kiểm đã merge)
Trình tự như các buổi trước:
1. `aws sts get-caller-identity` → tôi xác nhận.
2. `aws-up.sh --dry-run --with-backstage` → hỏi (vẫn dựng Backstage để kiểm hồi quy dashboard và hiển thị output AI).
3. Ghi nhật ký lệnh và commit.
4. `aws-up.sh --yes --with-backstage`. Chạy nền, khoảng 37 phút tới Backstage, smoke thêm khoảng 20 phút.

Kiểm trên cluster:
- **Hồi quy:**
  - `smoke.sh` PASS (ngưỡng A < 60, B ≥ 90, thứ hạng A < C < B, 3 scan `valid`).
  - 0 lỗi 401 trong log trivy-operator; có VulnerabilityReport cho 5 service và engine.
  - Điểm namespace `retail-store` và điểm toàn cluster (bấm Scan Now): lần đầu có CVE thật của 5 service. Ghi lại để so với các lab trước.
- **Q1 (CVSS fallback):**
  - Xem trực tiếp `VulnerabilityReport` của A trên cluster thật (`kubectl get vulnerabilityreports -n compliance-test -o json`) có trường `score` (> 0) trên các mục `severity: UNKNOWN` không.
  - Kiểm `severity_source: cvss_fallback` trên finding/check của A, kiểm log engine không có cảnh báo `fixable UNKNOWN ... have no positive CVSS score` bất thường, và đối chiếu điểm A có ra như dự kiến (~**17.31** Poor, `SC = 30`, High & Medium check FAIL) so với Trivy CI không.
- **AI (luồng A):**
  - `GET /health` báo AI sẵn sàng mà không tốn token.
  - AI summary của scan mới; recommendation AI cho 3 finding FAIL của A (Kyverno, Trivy check, kube-bench).
  - Mỗi lần gọi có `RecommendationRecord` với latency/token.
  - Chạy rubric trên bộ mẫu và lưu kết quả vào evidence.
- **Vòng khắc phục đầy đủ (lõi khoá luận, audit mục 7 bước 6), trên workload A:**
  1. Finding FAIL.
  2. Recommendation (rule và AI).
  3. Áp bản sửa qua commit GitOps (hỏi tôi trước khi push lên `main`).
  4. Argo CD sync.
  5. Scan lại; finding chuyển PASS và điểm A tăng.
  - Ghi scan ID, timestamp, digest và điểm trước/sau. Lab 3 đã làm vòng này cho rule; lần này thêm AI.
- **Retry 429:** nếu gặp, ghi log `retry` của collector.

Kết thúc:
1. Lưu evidence, che account id, Elastic IP và IP public bằng `<account-id>` và `<backstage-eip>`.
2. Hỏi tôi, rồi `aws-down.sh --dry-run` → `aws-down.sh --yes`.
3. Kiểm CLI độc lập: EKS, EC2, NAT, EIP, ELB, VPC, EBS, role `ecommerce-*`. Lớp nền còn: ECR, bucket state, OIDC, SSM.

## Tài liệu
- `docs/SETUP.md`:
  - Mục Backstage: cập nhật mặc định `t3.medium`.
  - Troubleshooting: chỉ lỗi gặp thật.
  - Thời gian lab 6.
- `compliance-engine/README.md` nếu đổi rule, API hoặc công thức.
- Bảng trạng thái #22–#27 và 5.4 trong `context/2026-11-15_testable-rebuild-progress.md`, kèm nhật ký lệnh.
- Context log cho từng luồng: `context/YYYY-MM-DD_<tên>.md`.
- `graphify update .` sau khi sửa code.
- `.md` và evidence commit thẳng `main`. Code đi qua PR.

## Quy tắc (nhắc lại những điều hay bị quên)
- Hỏi trước khi: merge, push code lên `main`, tạo hay huỷ tài nguyên AWS, đổi lớp nền, tách session.
- Không nhập hay in secret. Không commit account id, Elastic IP, IP public.
- Công thức chấm điểm là quyết định của tôi.
- Điểm đẹp trên fixture chưa phải là xong: phải có số trên cluster thật và kiểm `valid`, `coverage`, `sources`.
- Thay đổi dashboard phải mở bằng browser thật trên EC2.
- Context dễ đầy (buổi trước bị ngắt một lần): đọc log lớn bằng `grep`/`tail`, lưu output dài vào scratchpad, ghi nhật ký lệnh ngay sau mỗi bước AWS.

## Báo lại cuối buổi
- Bảng DoD theo từng luồng (A, D) và lab: đạt, một phần, chưa làm, kèm bằng chứng.
- Điểm A/B/C, `retail-store` và toàn cluster; điểm trước/sau của vòng khắc phục.
- Số liệu AI: số rule, latency trung bình/p95, token và chi phí mỗi recommendation, điểm rubric.
- Thời gian dựng/huỷ, chi phí ước tính, tài nguyên còn lại.
- Rủi ro còn lại và quyết định cần tôi chốt.

## Bài học môi trường (giữ từ các buổi trước)
- Python của repo: `compliance-engine/.venv/Scripts/python.exe`.
- AWS/terraform/kubectl chỉ có trong WSL. Gọi script từ Git Bash: `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-22.04 -- bash /mnt/c/.../script.sh`; trong script: `export PATH="$HOME/tools/bin:$PATH" AWS_PROFILE=idp`.
- Script chờ dùng `set -uo pipefail`, **không** `-e`, vì `kubectl get` trả lỗi khi chưa có resource sẽ làm script thoát im lặng.
- Line ending lẫn CRLF/LF: sửa file bằng Python ở dạng bytes.
- Log job CI: `gh api --allow-escape-sequences repos/tranduyloc895/idp-compliance-scorecard/actions/jobs/<id>/logs | sed 's/\x1b\[[0-9;]*m//g'`.
- Áp thay đổi Terraform tạo object Kubernetes mà Argo CD hay Helm đã tạo trên cluster đang chạy: import namespace, merge để Argo CD prune object của chart, rồi mới apply (xem Troubleshooting SETUP, dòng PR #21).
- `aws-up.sh` sẽ đặt mặc định `TF_VAR_instance_type=t3.medium` cho Backstage EC2 (luồng D).

## Chuyển sang buổi 7

### Việc chuẩn bị người dùng (buổi 7)
2. **GitHub OAuth App** (cho #25):
   - GitHub → Settings → Developer settings → OAuth Apps.
   - Tạo app với homepage `http://localhost:7007` và callback tạm `http://localhost:7007/api/auth/github/handler/frame`.
   - `aws-down.sh` huỷ cả module 05, nên **Elastic IP đổi sau mỗi lab**. Bạn sửa homepage và callback trong lab, sau khi `aws-up` in ra IP mới.
   - Giữ client id và secret trong `scripts/secrets.env`, tên `GITHUB_OAUTH_CLIENT_ID` và `GITHUB_OAUTH_CLIENT_SECRET`. `ssm-put-secrets.sh` chưa đọc hai tên này; luồng B thêm vào, sau đó bạn chạy lại script.
3. **GitHub token cho scaffolder** (cho #27): fine-grained PAT, chỉ cấp cho repo này, quyền Contents và Pull requests là Read and write. Giữ trong `scripts/secrets.env`, tên `GITHUB_SCAFFOLDER_TOKEN`; luồng C thêm tên này vào `ssm-put-secrets.sh`, sau đó bạn chạy lại script.

### Quyết định còn lại cho buổi 7 (Q3, Q4, Q6)
- **Q3. Golden Path và ECR cho service mới.**
  - Repo ECR do Terraform `03-ecr` quản lý. Phương án:
    - (a) Template tạo PR thêm tên repo vào `03-ecr` (cần `terraform apply` lớp nền mỗi service).
    - (b) Cho role CI quyền `ecr:CreateRepository` giới hạn prefix `golden/*`, để workflow tự tạo repo (đổi `04-oidc` một lần).
  - Phương án (b) đủ cho demo khoá luận.
- **Q4. Ngôn ngữ của skeleton Golden Path:** một ngôn ngữ trước (audit mục 7). Khuyến nghị Go (giống `catalog`, image nhỏ, build nhanh) hoặc Python (giống engine).
- **Q6. Đăng nhập guest khi đã có OAuth:** giữ guest cho lab và e2e, hay chỉ bật GitHub trên EC2?

### Luồng B — GitHub OAuth (#25), branch `feat/backstage-github-auth`
DoD:
1. Provider `github` trong `app-config.production.yaml`, client id/secret lấy từ env. Userdata EC2 đọc SSM `/idp/backstage/github-client-id`, `/idp/backstage/github-client-secret`. Thêm 2 tham số tuỳ chọn vào `ssm-put-secrets.sh`.
2. Sign-in resolver (`usernameMatchingUserEntityName` hoặc theo email), User entity của tôi trong `backstage/catalog/`, thuộc Group `platform-team`.
3. Guest theo quyết định Q6. E2E local vẫn xanh.
4. Nhớ bài học EC2: HTTP trên IP không phải secure context. **Cookie/popup OAuth phải được kiểm bằng browser thật trên EC2**, e2e không bắt được.

### Luồng C — Golden Path (#27), branch `feat/golden-path`
DoD:
1. Skeleton chạy được cho ngôn ngữ chọn ở Q4: source có `/health`, Dockerfile non-root, `readOnlyRootFilesystem` được, `catalog-info.yaml`, workflow CI (build, Trivy, push ECR theo Q3, ghi tag vào GitOps).
2. Template sinh **PR vào GitOps**: `idp-gitops/apps/<name>/values.yaml` (dùng chart `charts/microservice`) và Argo CD Application `idp-gitops/argocd/<name>-application.yml`. Manifest render ra phải pass 8 policy Kyverno (chạy `kyverno test` trong CI như A/B/C).
3. Thay đổi ECR/OIDC theo Q3: plan trước, hỏi trước khi apply lớp nền.
4. Test local: `yarn tsc`, chạy template bằng dry-run của scaffolder nếu có; render chart bằng `helm template` + `kubeconform`.

### Kiểm tra trên cluster (buổi 7)
- **OAuth (luồng B):** báo tôi Elastic IP mới và chờ tôi sửa homepage, callback của OAuth App; sau đó đăng nhập GitHub bằng browser thật trên `http://<backstage-eip>:7007`; trang `/compliance` vẫn đọc được dữ liệu qua proxy; chụp ảnh.
- **Golden Path (luồng C):**
  1. Chạy template trên EC2, tạo service demo `golden-demo`.
  2. PR vào GitOps; tôi duyệt merge.
  3. CI build/Trivy/push ECR.
  4. Argo CD deploy; pod Ready.
  5. Engine scan thấy workload mới và có điểm.
  - **Sau lab:** xoá service demo khỏi GitOps (PR) và repo ECR demo, nếu tôi đồng ý.
