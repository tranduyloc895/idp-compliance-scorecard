# Prompt buổi "điểm số đáng tin" — phần 2 (tiếp từ 2026-12-10)

Dán nguyên văn phần dưới đây vào đoạn chat mới (Claude Code, thư mục `C:\workspace\it\project\idp-compliance-scorecard`).

---

Tiếp tục buổi "điểm số đáng tin" của dự án IDP Compliance Scorecard. Phần 1 (2026-12-10) dừng vì đầy context. Mọi quy tắc, định nghĩa hoàn tất (DoD), trình tự và rủi ro trong `docs/plans/scoring-session-prompt.md` vẫn giữ hiệu lực, cùng các file prompt mà nó dẫn tới.

## Nắm context trước khi làm gì (bắt buộc, theo thứ tự)
1. `CLAUDE.md`.
2. `docs/plans/scoring-session-prompt.md`: đọc toàn bộ phần dưới dòng `---` (DoD 1–6, trình tự, quy tắc).
3. Branch `feat/sc-image-checks` (đã push, **chưa mở PR, chưa merge**):
   - Chạy `git log --oneline main..origin/feat/sc-image-checks`.
   - Đọc ba context log mới (có trên cả `main` và branch; code mà chúng mô tả chỉ có trên branch):
     - `context/2026-12-10_sc-image-checks-p2.md`
     - `context/2026-12-10_collector-retry-429.md`
     - `context/2026-12-10_dashboard-invalid-scan.md`
4. Trên branch: `compliance-engine/README.md` mục "Cách chấm điểm", `compliance-engine/tests/test_scorer/test_real_abc.py`, `idp-gitops/experiments/workload-b-excellent/{deployment,configmap}.yaml`, job `experiment-images` trong `.github/workflows/validate.yml`.
5. Chạy `git status`, `gh pr list --state all --limit 5`, `gh run list --branch feat/sc-image-checks --limit 3`.

Sau khi đọc: tóm tắt cho tôi trong 5–8 dòng, rồi **hỏi tôi quyết định còn treo về image B** (mục dưới) trước khi sửa gì. Chưa chạy lệnh AWS nào tạo hay đổi tài nguyên trước khi tôi xác nhận.

## Đã chốt ở phần 1 (không bàn lại)
- **Supply Chain chấm bằng phương án P2:** mỗi VulnerabilityReport (một container) sinh 3 check PASS/FAIL "không có CVE CRITICAL / HIGH / MEDIUM có bản sửa".
  - SC dùng đúng công thức và hằng số của Kyverno: `passed/total × 100`, trừ 15 cho mỗi check FAIL Critical và 5 cho mỗi check FAIL High, tối đa 50.
- **Đếm check:** chỉ finding `finding_type=check` được chấm và đếm. CVE là `finding_type=vulnerability`: lưu, hiển thị, có recommendation, nhưng không vào điểm và bộ đếm.
- **Ngưỡng:** A < 60, **B ≥ 90**, A < C < B. Không đặt C ∈ [60, 75]: với WS 45 và PC 66.67, C chỉ đạt Fair khi SC ≥ 82.9, điều không thể với image có CVE Critical.
- **B phải dùng image hiện hành.** A giữ `nginx:latest`, C giữ `nginx-unprivileged:1.24.0`.

## Đã làm trên branch (4 commit, CI `validate` xanh toàn bộ ở run 48463886840)
1. `6629e89` P2:
   - `FindingType` và cột `findings.finding_type`; check theo image trong `TrivyCollector`; scorer chỉ chấm check; bỏ `FAILURE_ONLY_SOURCES`.
   - `/findings?finding_type=`; contract plugin; `contract-check.mjs`; `engine-smoke.sh`.
   - `smoke.sh` thêm check ngưỡng và lấy đủ CVE qua nhiều trang.
   - Fixture thật A/B/C ở `compliance-engine/tests/fixtures/real_abc_20261207/`.
   - Job `experiment-images` (Trivy report-only cho image A/B/C).
2. `88d960d` Collector thử lại khi 429/503: tối đa 4 lần gọi, theo `Retry-After` (trần 10 s) hoặc chờ 1/2/4 s; trường mới `attempts` trong `source_status`. Có 11 test.
3. `c42f6df`:
   - Dashboard: scan không hợp lệ hiện "⚠ Invalid scan · coverage N%" kèm nguồn thiếu (thẻ cluster và card entity); biểu đồ xu hướng không vẽ scan không hợp lệ mà dùng vạch "invalid"; Domain Breakdown không vẽ thanh 0 cho miền lỗi.
   - Bỏ request `/findings` thiếu `scan_id` khi trang vừa tải.
   - E2E mock dữ liệu scan 2–4 của lab.
   - B chuyển sang image `nginx` chính thức + ConfigMap `nginx.conf` (nghe 8080, PID và thư mục tạm trong `/tmp`, UID 101, `readOnlyRootFilesystem`).
4. `ci(validate)`: summary của `experiment-images` liệt kê từng CVE có bản sửa.

`python -m pytest tests/ -q`: 126 passed. `yarn tsc` và `yarn contract:build` (WSL) pass. CI: pytest, engine-smoke + contract-check, backstage, backstage-e2e (gồm test scan không hợp lệ), kyverno-policies, k8s-manifests đều xanh.

## Quyết định còn treo: image của B (hỏi tôi trước)
Trivy trong CI (DB 2026-12-10), số CVE có bản sửa:

| Workload | Image | Critical / High / Medium | Điểm P2 |
|---|---|---|---|
| A | `nginx:latest` | 0 / 2 / 5 (glibc, zstd) | khoảng 17.3 Poor |
| C | `nginxinc/nginx-unprivileged:1.24.0` | 6 / 54 / 61 | 40.64 Poor |
| B (ứng viên 1, đã bỏ) | `nginxinc/nginx-unprivileged:1.30.6-alpine-slim` (chưa build lại từ 2026-10-19) | 4 / 7 / 10 | khoảng 75.38 Good |
| B (hiện trên branch) | `nginx:1.30.9-alpine-slim@sha256:42e4bf30…` (build 2026-12-09) | 0 / **1** (busybox CVE-2026-140044, sửa ở r32) / 1 (zlib) | **86.15 Good** |

B cần SC ≥ 67.5, tức image không còn CVE High nào có bản sửa. Image upstream không đảm bảo điều này ổn định. Các phương án đã trình bày:

1. **(Khuyến nghị) Tự build image B trong CI:**
   - Dockerfile `FROM nginx:1.30.9-alpine-slim@sha256:… ` + `RUN apk upgrade --no-cache`.
   - Trivy chặn nếu còn CVE Critical/High có bản sửa → push ECR → ghi digest vào GitOps.
   - Cần thêm repo vào `infrastructure/03-ecr/ecr.tf` (`local.repositories`) và quyền push ở `04-oidc` (đọc ARN qua remote state), tức **hai lần `terraform apply` trên lớp nền**. Phải hỏi tôi và cho xem plan trước.
2. Giữ image chính thức, hạ ngưỡng B xuống ≥ 75.
3. Giữ ngưỡng ≥ 90, kiểm lại image ngay trước lab (không lặp lại được).

## Việc còn lại theo DoD của `scoring-session-prompt.md`
- Làm theo quyết định image B; CI xanh. Cập nhật `test_real_abc.py` và `compliance-engine/README.md` nếu image hoặc ngưỡng đổi.
- **Mở PR** từ `feat/sc-image-checks`. Báo workflow nào sẽ chạy khi merge (`compliance-engine/**` → `ci-compliance-engine` build image và commit tag vào GitOps; `backstage/**` → `CI — backstage` push image) → **hỏi tôi trước khi merge**. Xoá branch sau khi merge.
- **Lab EKS** theo trình tự 6–7 của prompt gốc:
  - `aws sts get-caller-identity` → tôi xác nhận → `aws-up.sh --dry-run` → hỏi → `aws-up.sh --yes` (thêm `--with-backstage` để mở dashboard trên EC2, vì plugin đã đổi).
  - Kiểm trên cluster:
    - `smoke.sh` PASS, gồm `thresholds A < 60, B >= 90`.
    - **Pod B Ready** với image mới, ConfigMap và cổng 8080 (audit 5.5).
    - Điểm A/B/C thật.
    - Log engine có `retry` nếu gặp 429.
    - Mức `info` của Trivy: đếm `.report.vulnerabilities[].severity` trong `kubectl get vulnerabilityreports -n compliance-test -o json`. Giả thuyết: CVE mới công bố chưa được gán mức (UNKNOWN).
  - Mở dashboard trên EC2 bằng browser thật, chụp ảnh.
  - Lưu evidence (che account id, Elastic IP, IP) → hỏi tôi → `aws-down.sh --yes` → kiểm CLI độc lập.
- **Tài liệu:** `docs/SETUP.md` (ngưỡng mới, Troubleshooting nếu có lỗi mới), bảng trạng thái và nhật ký lệnh trong `context/2026-11-15_testable-rebuild-progress.md`, context log, `graphify update .`. `.md` và evidence commit thẳng `main`.
- **Báo lại cuối buổi** theo mục "Báo lại cuối buổi" của prompt gốc.

## Bài học môi trường (bổ sung 2026-12-10)
- **Python của repo:** `compliance-engine/.venv/Scripts/python.exe`. `python` hệ thống không có pytest.
- **Backstage trong WSL:** rsync như `backstage/README.md`, nhưng phải `export PATH="$HOME/tools/node24/bin:$PATH"` trong `bash -c`, vì `bash -lc` không nạp PATH đó.
- **Line ending:** `core.autocrlf=true`, nên working tree có file CRLF và file LF lẫn lộn. Khi sửa bằng script Python, đọc và ghi ở dạng bytes để giữ nguyên kiểu xuống dòng.
- **Log CI:**
  - `gh run view --log` chỉ chạy khi cả run xong.
  - Log từng job: `gh api --allow-escape-sequences repos/tranduyloc895/idp-compliance-scorecard/actions/jobs/<id>/logs`, rồi bỏ mã màu bằng `sed 's/\x1b\[[0-9;]*m//g'`.
- **Docker Hub API** (`hub.docker.com/v2/repositories/<repo>/tags`) cho biết ngày build và digest. `nginxinc/nginx-unprivileged` build lại chậm hơn nhiều so với `library/nginx`.
- **Job `docker-build (orders)`** có lúc fail vì không tải được Maven từ repo.maven.apache.org (lỗi mạng, không liên quan code). Chạy lại là được.
