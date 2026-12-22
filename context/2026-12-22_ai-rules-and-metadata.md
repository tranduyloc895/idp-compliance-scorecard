# Chặng 1 buổi 6 phần 2 — 30 rule-based recommendations, render theo workload thật và persist `raw_metadata`

**Ngày:** 2026-12-22
**Thành phần:** compliance-engine, backstage, docs
**Loại:** feature, fix, test

## Mô tả
Thực hiện Chặng 1 (PR `feat/ai-rules`) của luồng A (sửa các hạng mục phần rule-based và metadata trong **audit mục 5.4** và hoàn thiện phần chú thích sau PR #23):

1. **Sửa chú thích `tests/test_scorer/test_real_abc.py`:** ghi rõ `score` (CVSS v3) của workload A lấy từ Trivy CLI trong CI (`diag-trivy-severity` 2026-12-15), chưa quan sát trực tiếp trong `VulnerabilityReport` CRD trên cluster thật; `score = 6.5` cho các CVE `UNKNOWN` của C là giá trị giả định (synthetic).
2. **Persist `raw_metadata` và trả metadata gọn qua API:**
   - Thêm cột `raw_metadata` (`JSON`, nullable) trên `FindingRecord`, lưu trong `_run_scan_background()` và khôi phục trong `FindingRecord.to_unified()`.
   - Thêm `enrich_workload_metadata()` trong `app/normalizer/mapper.py` để truyền `container_name` và `image` từ Trivy `VulnerabilityReport` sang các finding Kyverno của cùng workload (vì Kyverno `PolicyReport` không chứa tên container/image).
   - Trả `severity_source` (`trivy` / `cvss_fallback` / `null`) và `metadata` (tập con an toàn: `container_name`, `image`, `policy`, `rule`, `check_level`, `fixable_count`, `vulnerability_id`, `vulnerability_ids`, `package`, `installed_version`, `fixed_version`, `score`, `cvss_fallback_count`, `unscored_fixable_unknown_count`, `test_number`) tại `GET /api/v1/findings` và `GET /api/v1/findings/{id}`.
   - Cập nhật contract phía Backstage plugin (`ComplianceApi.ts`, `adapters.ts`) và `scripts/contract-check.mjs`.
   - Ghi rõ trong `compliance-engine/README.md` rằng repo không dùng Alembic (`Base.metadata.create_all` không tự thêm cột vào DB đã tồn tại; DB local cũ cần tạo lại bằng `docker compose down -v`).
3. **Mở rộng và sửa `RuleBasedRecommender` (15 → 30 rule, đạt mục tiêu 20–30 rule của đề cương):**
   - Khớp chính xác theo nguồn thay vì keyword dễ đụng độ: Kyverno theo tên policy, Trivy tách rõ 3 check theo image (`TRV-IMG-CRITICAL/HIGH/MEDIUM` → `SC-002/003/004`) và CVE chi tiết (`finding_type=vulnerability` → `SC-005`), kube-bench theo đúng số control CIS (`CIS-3.2.1` → `CS-321`, không còn bắt nhầm sang `CS-001` API server).
   - Phủ đủ 8 policy Kyverno + 1 NetworkPolicy + 4 rule Trivy + toàn bộ 16 check kube-bench thực tế trên EKS (`CIS Amazon EKS Benchmark v1.2.0` mục 3.1, 3.2, 3.3) + 1 control plane `CIS-1.2.1`.
   - Xoá việc tái sử dụng sai `security-context-full.yaml` và `disallow-latest-tag.yaml`; tách template chuyên biệt cho từng control:
     - `WS-002` (`disallow-privilege-escalation.yaml`) chỉ đặt `allowPrivilegeEscalation: false`, không gộp `runAsNonRoot` (khắc phục lỗi phát hiện ở lab 3).
     - Các rule Trivy dùng `trivy-image-upgrade.yaml` và `trivy-cve-fix.yaml` (nâng base image/package + build CI).
     - Các rule kubelet/worker node trên EKS dùng `apiVersion: node.eks.aws/v1alpha1` (`NodeConfig`), cloud-init hoặc `eksctl`/Terraform `ami_type`, ghi rõ không sửa được bằng YAML workload và không áp dụng cho Fargate / EKS Auto Mode (riêng `CIS-3.2.8` ghi rõ là ngoại lệ bắt buộc trên EKS).
   - Render mọi template bằng `string.Template` với tên workload, namespace, container, image, CVE/package thật từ `raw_metadata` (có fallback đọc từ `description`), không còn placeholder (`YOUR_*`, `MY_PLATFORM`, `${...}`).
   - Thống nhất tham chiếu chuẩn giữa `rules.py` và `prompts.py`: **CIS Kubernetes Benchmark v1.8** (`5.2.6` privilege escalation, `5.2.7` non-root, `5.2.8/5.2.9` capabilities, `5.3.2` NetworkPolicy, `5.4.1` Secrets as files — không dùng nhầm cho `:latest`, `5.5.1` Image Provenance) và **CIS Amazon EKS Benchmark v1.2.0** (Section 3), kèm NSA/CISA v1.2 và NIST SP 800-190.
4. **Quyết định người dùng chốt đầu buổi 6 phần 2 (2026-12-22):**
   - **K1:** Mô hình 2 tầng — kiểm chứng tự động Tầng 1 (JSON schema, YAML parse, placeholder, kiểm thử áp dụng) + người dùng tự chấm tay theo bảng mù (blind) có neo tiêu chí ở Tầng 2.
   - **K2:** 20 finding mẫu × 2 chiến lược (`basic`, `context_enriched`) × 3 lần lặp = 120 calls (chấm tay lượt 1 = 60 mục; 3 lượt đo latency avg/p95, chi phí \$/1,000 lượt và độ ổn định).
   - **Model mặc định:** đổi sang `gemini-3.5-flash-lite` ở Chặng 2 (vì `gemini-2.5-flash` đã deprecated từ 2026-12-01 và tự động route sang `gemini-3.5-flash-lite`).

## Các file đã thay đổi
- `compliance-engine/app/models/finding.py` — thêm cột `raw_metadata` trên `FindingRecord`, truyền lại trong `to_unified()`.
- `compliance-engine/app/normalizer/mapper.py`, `compliance-engine/app/normalizer/__init__.py` — thêm `enrich_workload_metadata()`.
- `compliance-engine/app/api/routes/scan.py` — gọi `enrich_workload_metadata()` và lưu `raw_metadata` vào DB.
- `compliance-engine/app/api/routes/findings.py` — trả `severity_source` và `metadata` gọn qua `GET /findings` và `GET /findings/{id}`.
- `compliance-engine/app/recommender/rules.py` — viết lại 30 rules, exact source matching, dynamic template rendering và CIS references thống nhất.
- `compliance-engine/app/recommender/prompts.py` — thống nhất `CIS_BENCHMARK_CONTEXT` với CIS K8s v1.8 và CIS EKS v1.2.0.
- `compliance-engine/app/recommender/templates/*.yaml` — cập nhật 9 template cũ để render động, xoá `security-context-full.yaml`, thêm 17 template chuyên biệt cho Trivy và CIS EKS/kubelet/apiserver.
- `compliance-engine/tests/test_recommender/test_rules.py` — kiểm đủ 30/30 rule, không placeholder, toàn bộ 218 FAIL finding trong evidence thật 2026-12-10 và fixture `real_abc_20261207` đều khớp đúng rule và ra YAML hợp lệ.
- `compliance-engine/tests/test_api/test_findings_metadata.py` (mới) — kiểm `raw_metadata` round-trip, `enrich_workload_metadata` và API `severity_source`/`metadata`.
- `compliance-engine/tests/test_scorer/test_real_abc.py` — sửa chú thích nguồn `score` của A (Trivy CI) và `6.5` giả định của C.
- `compliance-engine/README.md` — ghi rõ cơ chế `Base.metadata.create_all` (không dùng Alembic).
- `backstage/plugins/compliance-scorecard/src/api/ComplianceApi.ts`, `adapters.ts`, `scripts/contract-check.mjs` — cập nhật contract `severity_source` và `metadata`.

## Kiểm chứng
- `pytest compliance-engine/tests/`: **189 passed**.
- `ruff check` trên các file mới/sửa: **All checks passed**.
- Kiểm parse YAML toàn repo: **ALL YAML OK**.
- `scripts/check-placeholders.sh`: **4/4 OK**.
- Backstage WSL `yarn tsc` + `yarn contract:build` + `node scripts/contract-check.mjs` (trên payload thật sinh từ pipeline `scenario-abc`): **contract-check: OK**.

## Ghi chú / Vấn đề còn lại
- Chờ người dùng duyệt merge PR `feat/ai-rules` trước khi sang Chặng 2 (`feat/ai-recommender`: ghi `RecommendationRecord` kèm token/chi phí/CSV export, cache theo `scan_id`, `health` không gọi generation, đổi model mặc định `gemini-3.5-flash-lite`, viết rubric `docs/experiments/ai-rubric.md` và script thực nghiệm offline).
