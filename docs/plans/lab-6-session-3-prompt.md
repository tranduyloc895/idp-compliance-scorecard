# Prompt buổi 6, phần 3 — Chặng 4: Lab EKS kiểm Q1 + AI + vòng khắc phục (lập 2026-12-22)

Cách dùng: mở đoạn chat mới khi có đủ ~2 giờ để chạy trọn vòng từ `aws-up` đến `aws-down`, dán khối này:

```text
Bắt đầu buổi 6 phần 3 (Chặng 4 — Lab EKS). Đọc docs/plans/lab-6-session-3-prompt.md và làm theo.
Làm mục "Nắm context" trước, tóm tắt 5–8 dòng, kiểm tra danh sách chuẩn bị và hỏi tôi xác nhận trước khi chạy lệnh AWS đầu tiên.
Chưa tạo, đổi hay huỷ tài nguyên AWS và chưa push/merge gì trước khi tôi xác nhận.
Đã chạy ssm-put-secrets.sh: <rồi / chưa>
Đã chấm bảng mù Tầng 2 (blind_scores_template.csv): <rồi (file: ...) / chưa>
```

---

## Người dùng chuẩn bị trước lab (trong WSL)
1. **Đưa `GEMINI_API_KEY` lên AWS SSM:**
   - File `scripts/secrets.env` đã có key (từ 2026-12-22, Free Tier 15 RPM cho `gemini-3.5-flash-lite`).
   - Trong WSL chạy:
     ```bash
     export PATH="$HOME/tools/bin:$PATH" AWS_PROFILE=idp
     bash /mnt/c/workspace/it/project/idp-compliance-scorecard/scripts/ssm-put-secrets.sh
     ```
   - Kết quả: SSM có thêm tham số thứ 7 `/idp/compliance/gemini-api-key` (6 tham số cũ giữ nguyên), và `k8s-secrets.sh` tự đưa vào Secret `compliance/compliance-engine-secrets` khi `aws-up.sh` chạy.
2. **(Tuỳ chọn) Chấm tay Tầng 2:** điền 3 cột `accuracy`, `applicability`, `specificity` (thang 1–5) vào `docs/evidence/ai/20261222-rubric/blind_scores_template.csv` dựa trên `blind_sheet.md` và `docs/experiments/ai-rubric.md` (không mở `blind_key.json` trước khi chấm xong). Nếu đã chấm, báo agent chạy `--decode-scores` để tổng hợp điểm Tầng 2 cùng báo cáo cuối buổi 6.

---

## Trạng thái khi kết thúc phần 2 (2026-12-22)
- `main` đã merge **PR #24** (`fd15209`, Chặng 1: 30 exact rules, template render động, `FindingRecord.raw_metadata`, API `severity_source`/`metadata`) và **PR #25** (`18f42a3`, Chặng 2–3: `RecommendationRecord` telemetry + CSV export, cache theo `scan_id`, 0-token `health_check`, model mặc định `gemini-3.5-flash-lite`, `retryDelay`, rubric 2 tầng + `run_ai_rubric.py`). Không còn PR hay branch mở.
- **Chặng 3 (Gemini thật, offline, Free Tier 15 RPM)** đã hoàn tất 120/120 calls AI + 20 rule tại `docs/evidence/ai/20261222-rubric/`:
  - `rule_based`: coverage 90.0% (18/20), `auto_pass` 90.0%, latency avg/p50/p95 = 0.49 / 0.48 / 1.00 ms, \$0.00 / 1,000 lượt.
  - `ai_basic`: coverage 100.0%, `scope_correct` 86.67%, `auto_pass` 86.67%, latency avg/p50/p95 = 3064.7 / 1630.5 / 8469.2 ms, tham chiếu \$0.76 / 1,000 lượt.
  - `ai_context_enriched`: coverage 100.0%, `scope_correct` **100.0%** (60/60), YAML OK 98.33%, `auto_pass` **98.33%**, latency avg/p50/p95 = 4038.2 / 2063.3 / 9753.5 ms, tham chiếu \$1.46 / 1,000 lượt.
- **AWS:** chỉ còn lớp nền (8 repo ECR, S3 state bucket, 1 OIDC provider, 6 tham số SSM — thành 7 sau khi chạy `ssm-put-secrets.sh`). Không có cluster hay EC2.
- **Điểm A/B/C:** số đo gần nhất trên cluster (lab 2026-12-10) là **A 31.15 / B 100 / C 40.64**; điểm **dự kiến** sau PR #23 là **A 17.31 / B 100 / C 40.64** (chưa từng kiểm trường `score` trong `VulnerabilityReport` thật trên EKS).

---

## Nắm context (theo thứ tự)
1. `CLAUDE.md`.
2. `docs/plans/lab-6-session-prompt.md`: các mục **"Lab EKS"**, **"Tài liệu"**, **"Quy tắc"**, **"Báo lại cuối buổi"**, **"Bài học môi trường"**.
3. `context/2026-12-22_ai-rules-and-metadata.md`, `context/2026-12-22_ai-recommender-tracking-rubric.md` và mục `2026-12-22` cuối `context/2026-11-15_testable-rebuild-progress.md`.
4. Kiểm tra nhanh (chỉ đọc): `git status`, `gh pr list`, `gh run list --limit 6` (xác nhận `CI — compliance-engine` và `CI — backstage` sau merge `18f42a3` đều đã xanh và `idp-gitops/compliance/compliance-engine/kustomization.yaml` đã trỏ tag `18f42a3`).
5. Kiểm tra xem image `workload-b-excellent` hiện tại đã cũ bao lâu (nếu > vài ngày, hỏi người dùng chạy `gh workflow run ci-workload-b.yml --ref main` trước khi dựng cluster để tránh CVE mới kéo B xuống dưới 90).

---

## Trình tự Chặng 4 — Lab EKS (hỏi trước mỗi bước AWS & mỗi lần push/merge)

### Bước 0 — Preflight & xác nhận
1. Nếu người dùng đã điền `blind_scores_template.csv`, chạy `--decode-scores` để ra `rubric_decoded.md/.json`.
2. Nếu người dùng chưa chạy `ssm-put-secrets.sh`, nhắc chạy hoặc hỏi xác nhận chạy `bash scripts/ssm-put-secrets.sh --dry-run` rồi chạy thật trong WSL để nạp `/idp/compliance/gemini-api-key`.
3. Kiểm tra `ci-workload-b.yml`: nếu image B cũ, hỏi người dùng kích hoạt `workflow_dispatch` trước khi dựng cluster.
4. Chạy `aws sts get-caller-identity` (WSL, `AWS_PROFILE=idp`) → người dùng xác nhận account.
5. Chạy `aws-up.sh --dry-run --with-backstage` → tóm tắt kết quả (xác nhận `k8s-secrets.sh` thấy đủ 7 tham số SSM gồm `gemini-api-key`, và image engine = `18f42a3` + image backstage mới nhất có trong ECR) → hỏi xác nhận.
6. Ghi nhật ký lệnh AWS vào `context/2026-11-15_testable-rebuild-progress.md` và commit trước khi chạy `aws-up`.
7. Chạy nền `aws-up.sh --yes --with-backstage` (mặc định `t3.medium` cho Backstage từ PR #22; ~37 phút tới Backstage + ~20 phút smoke; ước tính ~\$0.40/giờ).

### Bước 1 — Kiểm tra trên cluster (lưu toàn bộ output vào `docs/evidence/aws/<timestamp>-lab6/`)
1. **Hồi quy:**
   - `smoke.sh` PASS 15/15 (ngưỡng A < 60, B ≥ 90, thứ hạng A < C < B, 3 scan `valid`).
   - 0 lỗi 401 trong log `trivy-operator`; có `VulnerabilityReport` cho 5 service Retail Store + compliance-engine + A/B/C.
   - Ghi nhận điểm namespace `retail-store` và điểm toàn cluster (bấm **Scan Now** trên Backstage EC2 bằng browser thật để kiểm hồi quy dashboard).
2. **Kiểm Q1 (CVSS fallback) — kiểm ĐẦU TIÊN khi có VulnerabilityReport:**
   - Chạy `kubectl get vulnerabilityreports -n compliance-test -o json` kiểm trực tiếp xem mục `severity: UNKNOWN` của A có trường `score > 0` trên cluster thật không.
   - Kiểm `GET /api/v1/findings?workload=workload-a-poor&source=trivy` có `severity_source: "cvss_fallback"` và `metadata` đúng không; kiểm log engine không có cảnh báo `fixable UNKNOWN ... have no positive CVSS score` bất thường.
   - Đối chiếu điểm A thật: nếu có `score` thì xác nhận A ≈ **17.31** Poor (`SC = 30`); **nếu CRD thật không có trường `score`** thì A vẫn ~31.15 → báo người dùng, **không tự đổi công thức**.
3. **Kiểm AI (luồng A, audit 5.4) — chú ý API key là Free Tier 15 RPM, gọi cách nhau ≥ 5s:**
   - `GET /health`: xác nhận `dependencies.ai_recommender == "ok"` (0 token, dùng `models.get`).
   - `GET /api/v1/ai/summary` và `GET /api/v1/ai/remediation-plan`: kiểm hoạt động, trả `model`, `input_tokens`, `output_tokens`, `estimated_cost_usd`, và cache key theo `scan_id`.
   - Gọi `GET /api/v1/findings/{id}/recommendation` và `GET /api/v1/findings/{id}/ai-recommendation?strategy=context_enriched` cho **3 finding FAIL của A** (1 Kyverno, 1 Trivy image check, 1 kube-bench `CIS-3.2.1`), lưu response (kiểm template render thật không còn placeholder, kube-bench ra EKS `NodeConfig`).
   - Kiểm dashboard Backstage trên EC2 (`http://<backstage-eip>:7007/compliance`) hiển thị được AI Summary & AI Recommendation trên browser thật; chụp ảnh lưu evidence.
   - Gọi `GET /api/v1/recommendations/records` và `GET /api/v1/recommendations/export.csv` — lưu CSV evidence xác nhận mọi lần gọi rule & AI đều được ghi đủ `latency_ms`, `model`, `input_tokens`, `output_tokens`, `estimated_cost_usd`, `scan_id`.
4. **Vòng khắc phục đầy đủ (lõi khóa luận, audit mục 7 bước 6) trên `workload-a-poor`:**
   - Chọn 1 finding FAIL sạch dễ vá của A (ví dụ `KYV-require-labels-*` hoặc `KYV-require-resource-limits-*` — không phá `nginx:latest` chạy root cổng 80).
   - Lấy khuyến nghị cả rule và AI cho finding đó → áp bản vá qua commit GitOps (**hỏi người dùng trước khi push lên `main`**) → chờ Argo CD sync → trigger scan mới → xác nhận finding chuyển `FAIL → PASS`, điểm A tăng, và cache AI summary tự làm mới theo `scan_id` mới!
   - Ghi lại scan ID trước/sau, timestamp, digest và điểm trước/sau.
   - **BẮT BUỘC sau khi đo xong:** revert manifest của `workload-a-poor` về bản gốc (hỏi trước khi push lên `main`) để A vẫn là mẫu đối chứng Poor cho các lab sau.
5. **Retry 429:** nếu gặp 429 trong log collector hoặc Gemini `retryDelay` trong log engine, lưu đoạn log vào evidence.

### Bước 2 — Che evidence, huỷ hạ tầng và kiểm CLI độc lập
1. Che toàn bộ account ID, Elastic IP, IP public trong `docs/evidence/aws/...` bằng `<account-id>` và `<backstage-eip>`; chạy `scripts/check-placeholders.sh`.
2. Hỏi người dùng xác nhận → chạy `aws-down.sh --dry-run` → `aws-down.sh --yes`.
3. Kiểm CLI độc lập (chỉ đọc): 0 EKS, 0 EC2, 0 NAT, 0 EIP, 0 ELB, 0 VPC lab, 0 EBS, 0 role `ecommerce-*`. Lớp nền còn: 8 ECR, S3 state bucket, 1 OIDC provider, 7 tham số SSM.

### Bước 3 — Cập nhật tài liệu & báo cáo cuối buổi 6
- Cập nhật bảng điểm thật A/B/C trong `compliance-engine/README.md` (tách rõ số dự kiến cũ và số đo thật lab 6; thêm `[skip ci]` nếu chỉ sửa `.md` để không build lại image thừa, và tự chạy `scripts/check-placeholders.sh`).
- Cập nhật `docs/SETUP.md` (thời gian/chi phí lab 6, Troubleshooting nếu có lỗi mới gặp thật).
- Cập nhật bảng trạng thái audit 5.4 và nhật ký lệnh AWS trong `context/2026-11-15_testable-rebuild-progress.md` + viết context log `context/YYYY-MM-DD_aws-lab-6-ai-q1-e2e.md`.
- Báo lại cuối buổi đầy đủ theo mục **"Báo lại cuối buổi"** của `docs/plans/lab-6-session-prompt.md` (bảng DoD luồng A/D/lab, điểm A/B/C/`retail-store`/cluster, trước/sau vòng khắc phục, số liệu AI + rubric Tầng 1 & Tầng 2, thời gian/chi phí/tài nguyên còn lại).

---

## Quy tắc nhắc lại
- Hỏi trước mỗi lần merge, push lên `main`, hoặc lệnh tạo/đổi/huỷ tài nguyên AWS.
- Không nhập, đọc hay in giá trị secret. Không commit account ID, Elastic IP hay IP public.
- Số dự kiến và số đo trên cluster luôn ghi tách nhau.
- Commit chỉ sửa `.md` trong `compliance-engine/` thêm `[skip ci]` và tự chạy `scripts/check-placeholders.sh` trước.
- Buổi 7 (sau khi hoàn tất buổi 6): GitHub OAuth (#25) và Golden Path (#27) — xem mục "Chuyển sang buổi 7" trong `docs/plans/lab-6-session-prompt.md`.
