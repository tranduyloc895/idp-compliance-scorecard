# Q1(c): Suy severity theo CVSS v3 `score` trong `TrivyCollector` khi `trivy-operator` trả `UNKNOWN`

**Ngày:** 2026-12-15
**Thành phần:** compliance-engine, docs
**Loại:** fix, test

## Mô tả
Khắc phục hệ quả của bug upstream `aquasecurity/trivy-operator` (`pkg/vulnerabilityreport/io.go#L154`, issue `#3022`, `#3147`) đã xác định trong `context/2026-12-15_trivy-unknown-severity.md`: khi distro (Debian 13 trên `nginx:latest`) chưa gán mức cho CVE, Trivy để trống `SeveritySource` nên `trivy-operator` ghi `severity: UNKNOWN` vào `VulnerabilityReport`, dù vẫn luôn tính và ghi trường `score` (CVSS v3, `io.go#L167`).

Theo quyết định Q1(c) của người dùng (giữ nguyên công thức P2):
1. Viết hàm dùng chung `resolve_trivy_severity(raw_severity, raw_score)` cho cả `TrivyCollector._image_checks()` và `TrivyCollector._extract_vulnerabilities()`:
   - Chỉ suy theo thang CVSS v3 (`>= 9.0` → `critical`, `>= 7.0` → `high`, `>= 4.0` → `medium`, `> 0` → `low`) khi `severity` là `UNKNOWN` (hoặc trống) và `score > 0`.
   - Không bao giờ ghi đè mức độ mà Trivy đã gán sẵn.
2. Lưu `severity_source` (`"trivy"` hoặc `"cvss_fallback"`) vào `raw_data` của cả vulnerability finding và image check (kèm `cvss_fallback_count` và `unscored_fixable_unknown_count` trên check).
3. Với CVE `UNKNOWN` có `fixedVersion` nhưng thiếu `score` (rỗng hoặc `<= 0`): giữ nguyên `UNKNOWN`, đếm số entry + số CVE duy nhất và ghi `logger.warning(...)` kèm tên resource, namespace, image và danh sách CVE để không bỏ sót âm thầm.
4. Bổ sung unit test cho các mốc `9.0 / 7.0 / 4.0`, `score` rỗng/bằng 0/âm/NaN, không ghi đè mức có sẵn, kiểm `caplog` cảnh báo, và test pipeline thật A = `17.31` (`SC = 30.0`) / B = `100.0` / C = `40.64`.
5. Ghi rõ giới hạn vào `compliance-engine/README.md` (điểm CVSS có thể lệch mức của vendor, ví dụ `CVE-2026-84243`: vendor/Trivy `Medium` nhưng Red Hat CVSS `7.0` → `High`) và bổ sung mục kiểm `VulnerabilityReport` thật của A trên cluster vào `docs/plans/lab-6-session-prompt.md`.

## Các file đã thay đổi
- `compliance-engine/app/collector/trivy.py` — thêm `resolve_trivy_severity`, cập nhật `_image_checks()` và `_extract_vulnerabilities()`, thêm log cảnh báo cho fixable `UNKNOWN` không có `score`.
- `compliance-engine/tests/test_collector/test_trivy_severity_fallback.py` (mới) — 25 test cases kiểm các mốc CVSS, score rỗng/0, không ghi đè, `severity_source` và `WARNING` log.
- `compliance-engine/tests/test_scorer/test_real_abc.py` — thêm `test_abc_scores_with_cvss_fallback` (A `17.31` / B `100.0` / C `40.64`) và làm rõ docstring cho snapshot 2026-12-07.
- `compliance-engine/README.md` — mô tả cơ chế fallback CVSS v3, giới hạn lệch mức vendor (`CVE-2026-84243`), cập nhật bảng điểm A/B/C.
- `docs/plans/lab-6-session-prompt.md` — cập nhật quyết định Q1(c) và mục kiểm `score` trong `VulnerabilityReport` của A ở lab EKS.

## Ghi chú / Vấn đề còn lại
- Trên cluster EKS ở lab cuối buổi 6 cần xác minh trực tiếp `VulnerabilityReport` của A có trường `score` đúng như code `trivy-operator` `io.go#L167` và điểm A đạt ~`17.31` Poor (`SC = 30`).
