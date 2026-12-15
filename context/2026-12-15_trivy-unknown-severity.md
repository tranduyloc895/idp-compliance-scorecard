# Điều tra Q1: Trivy `UNKNOWN` severity trên cluster so với High/Medium trong CI

**Ngày:** 2026-12-15
**Thành phần:** compliance-engine, gitops
**Loại:** experiment

## Dữ kiện

- **Trên cluster EKS (lab 2026-12-10, `docs/evidence/aws/20261210T062126Z-smoke/`):**
  - Workload A (`docker.io/library/nginx@sha256:de707b1306d43065f013aa76e07e2730dc380dd813e45cfd4d36a3cd54fc195d`): `VulnerabilityReport` có 13 finding thuộc 7 CVE (`CVE-2026-124851`, `CVE-2026-136270`, `CVE-2026-115819`, `CVE-2026-121757`, `CVE-2026-121758`, `CVE-2026-124024`, `CVE-2026-84243`), toàn bộ mang severity `UNKNOWN` (normalizer đưa về `info`). Vì vậy 3 check P2 (Critical/High/Medium) của A đều PASS và `SC = 75.0`, overall `31.15 Poor`.
  - Workload C (`docker.io/nginxinc/nginx-unprivileged@sha256:f9dc6a4b27715a9cf0cecf0780c8b84df9a6eb31f18a67ba0d63e4f99cc5c8e9`): `VulnerabilityReport` có 179 finding (`critical: 9, high: 59, medium: 29, info/UNKNOWN: 82` — 55 CVE `UNKNOWN` duy nhất).
- **Trên GitHub Actions CI (`validate.yml` job `experiment-images`, Trivy `v0.70.0`):**
  - Cả run `48491547080` (2026-12-10) lẫn `49481613124` (2026-12-15) quét `nginx:latest` với `severity: CRITICAL,HIGH,MEDIUM`, `ignore-unfixed: true` đều báo **cùng 7 CVE (13 finding)** là **2 High (`CVE-2026-124851`, `CVE-2026-136270`) + 5 Medium (`CVE-2026-115819`, `CVE-2026-121757`, `CVE-2026-121758`, `CVE-2026-124024`, `CVE-2026-84243`)**.
- **Đính chính:** giả thuyết trước đây trong `context/2026-12-10_trivy-ecr-irsa.md` và `context/2026-12-10_sc-image-checks-p2.md` rằng "`UNKNOWN` là CVE mới công bố chưa được chấm mức" là **sai**.

## Giả thuyết lệch phiên bản Trivy bị loại

Chạy workflow chẩn đoán `diag-trivy-severity` (run [`49484753304`](https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/49484753304), 2026-12-15) trên **đúng 2 digest của A và C từ lab 2026-12-10**, dùng chung 1 Trivy DB (`UpdatedAt: 2026-12-15T01:13:46Z`, `0.70.0` chấp nhận shared DB không cần fallback):

| Image | Trivy `0.70.0` (`filtered`) | Trivy `0.76.1` (`filtered`) | Trivy `0.70.0` (`all`) | Trivy `0.76.1` (`all`) |
|---|---|---|---|---|
| Workload A digest | `{"HIGH":3,"MEDIUM":10}` | `{"HIGH":3,"MEDIUM":10}` | `{"HIGH":3,"LOW":6,"MEDIUM":10,"UNKNOWN":51}` | `{"HIGH":3,"LOW":6,"MEDIUM":10,"UNKNOWN":51}` |
| Workload C digest | `{"CRITICAL":9,"HIGH":80,"MEDIUM":90}` | `{"CRITICAL":9,"HIGH":80,"MEDIUM":90}` | `{"CRITICAL":9,"HIGH":80,"LOW":50,"MEDIUM":90,"UNKNOWN":12}` | `{"CRITICAL":9,"HIGH":80,"LOW":50,"MEDIUM":90,"UNKNOWN":12}` |

- Kết quả giữa `0.70.0` và `0.76.1` **trùng khớp 100%** trên cả A và C.
- Kết luận: **lệch phiên bản Trivy (`0.70.0` vs `0.76.1`) KHÔNG phải nguyên nhân.**
- *Giới hạn ghi nhận:* DB ngày 2026-12-15 không phải DB tại thời điểm lab 2026-12-10.

## Nguyên nhân: lỗi chuyển đổi severity trong `trivy-operator` (`pkg/vulnerabilityreport/io.go`)

1. Chart `trivy-operator` `0.38.1` triển khai `mirror.gcr.io/aquasec/trivy-operator:0.36.1` với `trivy.tag: "0.76.1"`, `trivy.severity: "CRITICAL,HIGH,MEDIUM"`, `trivy.ignoreUnfixed: "true"`.
2. Khi chạy scan job, `trivy-operator` truyền `TRIVY_SEVERITY=CRITICAL,HIGH,MEDIUM` vào Trivy CLI, nên Trivy chỉ trả về đúng 13 finding H/M của A (không có LOW/UNKNOWN).
3. Tuy nhiên, A dùng **Debian 13 (`debian 13.8`)** và Debian chưa công bố mức độ cho 7 CVE này (`VendorSeverity` chỉ có `redhat`, `ubuntu`, `alma`, ... không có key `debian`). Khi đó Trivy suy severity từ vendor khác (`HIGH`/`MEDIUM`) nhưng **để trống `SeveritySource`** (`""` / `null`) trong JSON — xuất hiện giống hệt ở cả `0.70.0` và `0.76.1` cho toàn bộ 13/13 finding của A.
4. Khi `trivy-operator` parse JSON để dựng `VulnerabilityReport` ([`pkg/vulnerabilityreport/io.go#L153-L154`](https://github.com/aquasecurity/trivy-operator/blob/v0.36.1/pkg/vulnerabilityreport/io.go#L153-L154)), code lại tra bảng `VendorSeverity` thay vì lấy `sr.Severity`:
   ```go
   // if SeveritySource is empty or not present in VendorSeverity map, default to "UNKNOWN"
   severity := sr.VendorSeverity[sr.SeveritySource].String()
   ```
   Với `sr.SeveritySource == ""`, `VendorSeverity[""]` cho zero-value `UNKNOWN` và ghi đè `UNKNOWN` vào CRD.
5. **Đối chiếu chéo trên Workload C:** trong `0.76.1-c-filtered.json` (179 finding), có đúng **82 finding (55 CVE duy nhất)** bị rỗng `SeveritySource`, và **55/55 CVE này trùng khớp 100%** với 82 finding `info`/`UNKNOWN` của C trên cluster thật (`docs/evidence/aws/20261210T062126Z-smoke/findings-workload-c-fair-trivy-cves.json`).
6. Lỗi này khớp hoàn toàn với 2 upstream issue đang **OPEN** trên `aquasecurity/trivy-operator`: [#3022](https://github.com/aquasecurity/trivy-operator/issues/3022) và [#3147](https://github.com/aquasecurity/trivy-operator/issues/3147). Tag mới nhất `v0.37.0` của `trivy-operator` có **diff rỗng** trên `pkg/vulnerabilityreport/io.go` so với `v0.36.1` (chưa sửa).

## Các phương án sửa và tác động lên điểm A/B/C

Kiểm tra trường dữ liệu trên `0.76.1-{a,c}-filtered.json` và `io.go#L167`:
- `trivy-operator` **luôn** tính và ghi trường `Score` vào mọi `v1alpha1.Vulnerability` trong `VulnerabilityReport` (`Score: GetScoreFromCVSS(GetCvssV3(sr.CVSS))`, không phụ thuộc `additionalVulnerabilityReportFields`).
- Toàn bộ **13/13** finding rỗng `SeveritySource` của A (V3Score: `4.8`–`7.8`) và **82/82** của C đều có `V3Score > 0`. (Lưu ý: API `GET /api/v1/findings` hiện không trả `raw_metadata`, nhưng `TrivyCollector._extract_vulnerabilities` ở `compliance-engine/app/collector/trivy.py:182` đã đọc `vuln.get("score", 0.0)`.)

Đánh giá từng phương án:

1. **(a) Nâng cấp chart `trivy-operator`:** Hiện **chưa khả thi** — bản mới nhất `v0.37.0` vẫn giữ nguyên dòng `io.go#L154` và 2 issue `#3022`, `#3147` vẫn đang mở.
2. **(b) Đổi `trivy.tag` sang bản Trivy khác có điền `SeveritySource`:** **Bị loại** — cả `0.70.0` và `0.76.1` đều để trống `SeveritySource` khi OS vendor (`debian`) chưa rating.
3. **(c) Collector suy severity từ `score` (CVSS v3) khi `severity == "unknown"` (KHUYẾN NGHỊ):**
   - Trong `compliance-engine/app/collector/trivy.py`, cả `_image_checks()` và `_extract_vulnerabilities()`: nếu `vuln.severity == "UNKNOWN"` và `vuln.score > 0`, map theo chuẩn CVSS v3 (`>= 9.0 → critical`, `>= 7.0 → high`, `>= 4.0 → medium`, `> 0 → low`).
   - *Lưu ý độ lệch nhỏ:* với `CVE-2026-84243`, Trivy chấm `MEDIUM` (theo vendor), nhưng `redhat` CVSS V3Score là `7.0` (ngưỡng CVSS High). Tuy vậy ở Workload A cả `CVE-2026-136270` (7.8) và `CVE-2026-124851` (7.5) đều là High và 4 CVE glibc còn lại là Medium (`4.8–5.9`), nên kết quả check P2 khớp hoàn toàn với Trivy CLI (`Critical: PASS, High: FAIL, Medium: FAIL`).
   - *Tác động điểm (chạy bằng `ComplianceScorer` thật trên dữ liệu A 2026-12-10):*
     - **Workload A:** `SC` giảm từ `75.0 (4/5)` → **`30.0 (2/5)`** (`C PASS, H FAIL, M FAIL`); `overall` giảm từ `31.15 Poor` → **`17.31 Poor`**.
     - **Workload B (0 CVE):** giữ nguyên **`100.0 Excellent`**.
     - **Workload C:** `C/H/M` đã FAIL sẵn; giữ nguyên **`40.64 Poor` (`SC 20.0`)**.
     - Giữ nguyên công thức P2 (3 check C/H/M), ngưỡng A < 60, B ≥ 90, thứ hạng A < C < B. Không cần chờ upstream `trivy-operator`.
4. **(d) Thêm `trivy.additionalVulnerabilityReportFields`:** `AdditionalFields` trong `io.go#L131-L139` chỉ có `Description, Links, CVSS, Target, Class, PackageType, PkgPath` — **không có `VendorSeverity` hay `Severity`**. `Score` đã có sẵn nên không cần thêm `CVSS` (trừ khi muốn đối chiếu vector/vendor).

**Evidence:** [`docs/evidence/ci/20261215-trivy-severity/`](../docs/evidence/ci/20261215-trivy-severity/README.md).
