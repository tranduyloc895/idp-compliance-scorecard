# Compliance Engine

Python 3.12 / FastAPI backend cho Continuous Compliance Scorecard. Luồng xử lý: collector → normalizer → scorer → recommender.

## Modules
- `collector/`: đọc PolicyReport/ClusterPolicyReport (Kyverno), VulnerabilityReport (Trivy Operator) và kết quả kube-bench. Trạng thái mỗi nguồn là `ok`, `empty` hoặc `error` (audit 5.2).
- `normalizer/`: chuyển dữ liệu về Unified Compliance Finding và gộp cùng một check trên Deployment/ReplicaSet/Pod.
- `scorer/`: chấm điểm theo phạm vi (cluster, namespace, workload, infrastructure) và 4 miền.
- `recommender/`: khuyến nghị theo rule và bằng AI (Gemini).
- `api/`: REST API `/api/v1` (scans, scores, findings, recommendations, ai) và `GET /metrics`.

Chạy test: `python -m pytest tests/ -q` (Python ≥ 3.12).

## Cơ sở dữ liệu (không dùng Alembic)
Schema PostgreSQL được khởi tạo lúc startup bằng `Base.metadata.create_all` trong `app/main.py` (không dùng Alembic migration). `create_all` chỉ tạo bảng chưa tồn tại, **không tự thêm cột vào bảng đã có** (ví dụ `findings.raw_metadata`, `recommendations.input_tokens/output_tokens/estimated_cost_usd/error/rule_id`, `ai_summaries.model/input_tokens/output_tokens/estimated_cost_usd`). Lab EKS luôn dựng PostgreSQL trắng nên hoạt động bình thường; nếu chạy DB local cũ từ trước, cần xoá volume và tạo lại (`docker compose down -v`).

## AI Recommender & Đo đạc thực nghiệm
- **Model mặc định:** `gemini-3.5-flash-lite` (override qua `GEMINI_MODEL`; từ 2026-12-01 Google deprecate `gemini-2.5-flash` và tự động định tuyến sang `gemini-3.5-flash-lite`).
- **Telemetry & xuất CSV:** mọi lần gọi rule hoặc AI (kể cả lỗi) được ghi vào `recommendations` với `latency_ms`, `model`, `input_tokens`, `output_tokens` (gồm thinking tokens), `estimated_cost_usd`, `scan_id`, `error`. Truy vấn thống kê tại `GET /api/v1/recommendations/records` và xuất CSV tại `GET /api/v1/recommendations/export.csv`.
- **Cache theo `scan_id`:** Redis cache cho AI summary (`ai:summary:scan:{scan_id}`), remediation plan (`ai:remediation-plan:scan:{scan_id}`) và AI recommendation (`ai_rec:{scan_id}:{finding_id}:{strategy}`) tự làm mới khi có scan mới.
- **YAML diff:** mỗi khuyến nghị có `diff: {status, text}`, so bản vá với cấu hình workload đã lưu ở lần quét (`recommender/patch_diff.py`). Diff không gồm env, command, args và lệnh exec của probe vì collector cố ý không thu thập. `status`: `changed`, `unchanged`, `new_resource`, `no_context`, `not_comparable`, `withheld`, `invalid_yaml`.
- **So sánh ba phương án** (`/compare-recommendations`) dùng chung cache với `/ai-recommendation`. Khi đo độ trễ phải thêm `?refresh=true` để gọi Gemini thật.
- **Health check không tốn token:** `GET /health` gọi `models.get(model=...)` (metadata-only, 0 token, cache 60s), không gọi `generate_content`.
- **Thực nghiệm rubric offline:** xem `docs/experiments/ai-rubric.md`, bộ mẫu `docs/experiments/sample-findings-20.json` và script `compliance-engine/scripts/run_ai_rubric.py`.

## Số liệu Prometheus (`GET /metrics`)

| Số liệu | Nhãn | Ý nghĩa |
|---|---|---|
| `compliance_scans_total` | `result`: valid, invalid, failed | Số lần quét |
| `compliance_scan_duration_seconds` | – | Thời gian một lần quét |
| `compliance_last_scan_timestamp_seconds` | – | Lần quét xong gần nhất |
| `compliance_source_up` | `source` | 1 khi nguồn có dữ liệu |
| `compliance_score` | `scope`, `workload_namespace`, `workload` | Điểm hợp lệ gần nhất; điểm không hợp lệ bị xóa khỏi số liệu |
| `compliance_failed_checks` | `severity` | Phép kiểm tra không đạt trên toàn cụm |
| `compliance_ai_requests_total` | `operation`, `result`: ok, withheld, error | Lần gọi Gemini |
| `compliance_ai_cache_hits_total` | `operation` | Khuyến nghị lấy từ cache |
| `compliance_ai_request_duration_seconds` | `operation` | Độ trễ Gemini |
| `compliance_ai_tokens_total`, `compliance_ai_cost_usd_total` | `direction` (token) | Token và chi phí ước tính |

Các gauge chỉ có giá trị sau lần quét đầu tiên kể từ khi Pod khởi động.

## Cách chấm điểm

### Finding: check và vulnerability
Mỗi finding có `finding_type`:

| `finding_type` | Là gì | Chấm điểm và đếm |
|---|---|---|
| `check` | Kết quả PASS/FAIL của một kiểm tra: Kyverno rule, CIS test của kube-bench, **check theo image** của Trivy | Có |
| `vulnerability` | Một CVE cụ thể Trivy tìm thấy trong image: bằng chứng cho check theo image | Không. Vẫn lưu, hiện trong bảng findings và có recommendation |

**Check theo image (Trivy).** Mỗi VulnerabilityReport (một container của một workload) sinh ba check, mỗi check có severity bằng mức đang kiểm:
- "image không có CVE CRITICAL có bản sửa"
- "image không có CVE HIGH có bản sửa"
- "image không có CVE MEDIUM có bản sửa"

Check PASS khi có 0 CVE ở mức đó có `fixedVersion`. Report có 0 CVE vẫn sinh đủ ba check PASS, nên đó là bằng chứng image sạch, khác với trường hợp không có report. CVE mức LOW hoặc UNKNOWN (`info`) không được chấm. Ba mức này khớp bộ lọc `trivy.severity` của trivy-operator.

**Fallback CVSS v3 khi `trivy-operator` ghi đè `UNKNOWN` (chốt 2026-12-15, Q1c).** Trên các image Debian/Ubuntu có CVE chưa được distro gán mức, Trivy CLI tự suy `Severity` từ vendor khác nhưng để trống `SeveritySource`; `trivy-operator` (`pkg/vulnerabilityreport/io.go#L154`, upstream `#3022`, `#3147`) lại tra `VendorSeverity[SeveritySource]` nên ghi `severity: UNKNOWN` vào CRD, dù vẫn điền trường `score` (CVSS v3, `io.go#L167`). `TrivyCollector` dùng hàm chung `resolve_trivy_severity` cho cả `_image_checks()` và `_extract_vulnerabilities()`:
- Chỉ suy mức theo thang CVSS v3 (`≥ 9.0` Critical, `≥ 7.0` High, `≥ 4.0` Medium, `> 0` Low) khi `severity` là `UNKNOWN` và `score > 0`; **không bao giờ ghi đè** mức độ Trivy đã có sẵn.
- Ghi `severity_source` (`trivy` hoặc `cvss_fallback`) vào `raw_data` để phân biệt nguồn gốc mức độ.
- Nếu CVE `UNKNOWN` có bản sửa nhưng thiếu `score` (rỗng hoặc `≤ 0`), giữ nguyên `UNKNOWN`, đếm (`unscored_fixable_unknown_count`) và ghi log `WARNING`, không âm thầm bỏ qua.

### Miền và trọng số
| Miền | Trọng số | Nguồn |
|---|---|---|
| Cluster Security | 35% | kube-bench (section 1–3) |
| Workload Security | 35% | Kyverno (run-as-non-root, privilege escalation, drop capabilities, read-only rootfs) |
| Supply Chain | 20% | Kyverno `disallow-latest-tag` + check theo image của Trivy |
| Platform Config | 10% | Kyverno (resource limits, probes, labels) |

### Công thức
Với mỗi miền ở trạng thái `ok`, tính trên các **check** của miền:

```
base    = passed / total × 100
penalty = 15 × (số check FAIL mức Critical) + 5 × (số check FAIL mức High), tối đa 50
score   = clamp(base − penalty, 0, 100)
overall = Σ trọng số × score / Σ trọng số, chỉ trên các miền ok
```

- Một miền chỉ được chấm khi mọi nguồn bắt buộc của phạm vi có dữ liệu. Ngược lại miền có trạng thái `missing` hoặc `error` và `score = null` (audit 5.2).
- `coverage` = tổng trọng số các miền `ok` / tổng trọng số các miền áp dụng. `valid` = (`coverage` = 1).
- Phạm vi workload không có miền Cluster Security, nên overall = (0.35·WS + 0.2·SC + 0.1·PC) / 0.65.
- Bộ đếm (`total_findings`, `total_failed`, `critical_violations`, `high_violations`, `source_counts`) chỉ đếm check.
- Phân loại: Excellent ≥ 90, Good ≥ 75, Fair ≥ 60, Poor < 60.

### Vì sao chấm theo image (phương án P2, chốt 2026-12-10)
- **Công thức cũ không hợp với Trivy:** Trivy chỉ báo lỗ hổng, không báo kiểm tra đạt. Khi mỗi CVE là một FAIL, `base` gần 0 với mọi image có vài chục CVE, bất kể mức nghiêm trọng. Lab 2026-12-07 cho Supply Chain = 0 ở mọi phạm vi.
- **Check theo image** biến danh sách CVE thành tiêu chí đạt/không đạt (kiểu quality gate "không có CVE Critical có bản sửa"). Supply Chain được chấm bằng đúng công thức và hằng số dùng cho Kyverno, không thêm hằng số mới.
- **Hạn chế:**
  - Không phân biệt image có 1 hay 14 CVE Critical. Mức LOW/UNKNOWN (khi không có `score > 0`) không được chấm.
  - **CVSS fallback có thể lệch mức độ của vendor:** khi `trivy-operator` làm mất `Severity` gốc và collector phải suy từ `score` (CVSS v3), điểm CVSS có thể khác mức mà vendor/Trivy gán (ví dụ trên `nginx:latest`: `CVE-2026-84243` được vendor/Trivy xếp `Medium`, nhưng CVSS v3 của Red Hat là `7.0` nên theo thang CVSS thành `High`).
  - **Không chấm NetworkPolicy:** không policy nào trong 8 policy Kyverno kiểm NetworkPolicy, dù đề cương 4.1.4 có nêu. Rule khuyến nghị `require-network-policy` đã có nhưng không finding nào kích hoạt. NetworkPolicy của workload B vì vậy không ảnh hưởng tới điểm. Giữ nguyên để không làm lệch số A/B/C đã đo (audit 5.5, quyết định D5 Buổi 8).
  - **C không đạt Fair như đề cương dự kiến (65–70):** đo thật là 40.64 Poor. Lý do ở cuối mục này.

Điểm A/B/C tính bằng `tests/test_scorer/test_real_abc.py`. Số đo thật gần nhất trên cluster (**lab 6, 2026-12-23**, đã bật fallback CVSS v3): **A 31.15, B 100, C 40.64** (`valid=true`, `coverage=1.0`, hạ tầng **28.75** (sai do kube-bench đọc nhầm file cấu hình; số đúng là **81.25**, đo ngày 2026-12-27 sau PR #38, xem `docs/evidence/aws/20261227T081500Z-lab9/`), namespace `retail-store` **7.98**, toàn cluster **20.37**). Trên cluster thật, trường `score` (CVSS v3) **có tồn tại** trong `VulnerabilityReport` CRD cho 100% CVE `UNKNOWN` của C (`82/82` → `cvss_fallback_count`: 2 Critical, 26 High, 28 Medium) và `retail-store` (`catalog` 39/39, `catalog-mysql` 52/52, `orders-postgres` 52/52, `ui` 7/7). Riêng A hôm 2026-12-23 đạt 31.15 (`SC = 75`) không phải do thiếu `score`, mà vì `nginx:latest` (không ghim digest) đã kéo bản mới (`sha256:d7651a0bea49...`) có **0 CVE** thật sự; số **17.31** bên dưới là điểm **dự kiến** cho digest cũ của lab 2026-12-10.

| Workload | Image | SC | Điểm |
|---|---|---|---|
| A `workload-a-poor` (**đo thật lab 6, 2026-12-23**) | `nginx:latest@sha256:d7651a0bea49...` (0 CVE thực tế tại thời điểm quét; chỉ FAIL Kyverno `disallow-latest-tag`) | 75 | **31.15 Poor** |
| A `workload-a-poor` (**dự kiến** trên digest lab 2026-12-10 có fallback CVSS) | `nginx:latest` (7 CVE / 13 finding `UNKNOWN` ở lab 2026-12-10, ghép `score` 4.8–7.8 từ Trivy CI → High & Medium FAIL) | 30 | 17.31 Poor *(dự kiến)* |
| C `workload-c-fair` (**đo thật lab 6, 2026-12-23**, có `cvss_fallback`) | `nginx-unprivileged:1.24.0` (179 CVE: 9 Critical, 59 High, 29 Medium, 82 `UNKNOWN` có `score > 0` → 8/65/49 fixable C/H/M sau fallback) | 20 | **40.64 Poor** |
| B, image cũ | `nginx-unprivileged:1.27.0` (14 Critical, 57 High, 44 Medium) | 20 | 75.38 Good |
| B, image hiện hành (**đo thật lab 6, 2026-12-23**) | tự build: `nginx:1.30.9-alpine-slim` chính thức (ghim digest) + `apk upgrade`, push ECR `retail-store/workload-b-excellent:61564db-3` (0 CVE C/H/M) | 100 | **100 Excellent** |
| B, image hiện hành còn CVE Medium | như trên | 80 | 93.85 Excellent |

Ngưỡng đã chốt: A < 60, B ≥ 90, A < C < B.

**Vì sao B tự build image (chốt 2026-12-10, phương án 1a).** B cần SC ≥ 67.5 để đạt 90, tức image không còn CVE High nào có bản sửa. Image upstream không đảm bảo điều này: `nginx:1.30.9-alpine-slim` chính thức còn busybox CVE-2026-140044 (High, sửa ở r32), nên B chỉ đạt 86.15 (Good). CI `ci-workload-b.yml` build `image/Dockerfile` (image chính thức + `apk upgrade`), **chặn push khi Trivy còn thấy CVE CRITICAL/HIGH có bản sửa**, rồi ghi `tag@digest` vào manifest. Với Kyverno 9/9 PASS, gate này bảo đảm B ∈ {93.85, 100} tại thời điểm build. CVE mới công bố sau lúc build vẫn có thể làm check High FAIL trên cluster; chạy lại workflow (workflow_dispatch) ngay trước lab.

Với Workload Security 45 và Platform Config 66.67, C chỉ đạt Fair khi SC ≥ 82.9, điều không thể với image có CVE Critical. Vì vậy C được kỳ vọng nằm giữa A và B, không nhất thiết Fair.
