# Supply Chain chấm bằng check theo image (phương án P2), đổi image workload B

**Ngày:** 2026-12-10
**Thành phần:** compliance-engine, gitops, backstage, other (scripts, CI)
**Loại:** fix

## Mô tả
Buổi "điểm số đáng tin" (`docs/plans/scoring-session-prompt.md`), vấn đề 1, branch `feat/sc-image-checks`.

### Vấn đề
Lab 2026-12-07 cho Supply Chain (SC) = 0 ở mọi phạm vi.
- Trivy chỉ báo lỗ hổng: mỗi CVE là một FAIL, không có PASS. Công thức `base = passed / total` vì vậy cho gần 0 với mọi image có vài chục CVE, bất kể mức nghiêm trọng.
- Image của B (`nginx-unprivileged:1.27.0`) có 14 CVE Critical và 57 High có bản sửa, nhiều hơn image của A. Ghim version cũ không làm supply chain tốt hơn.

### Phương án được người dùng chọn (2026-12-10)
Phương án 3 trong buổi: **P2 + đổi image B, C nằm giữa A và B.**

1. **Check theo image (P2).** Mỗi VulnerabilityReport (một container) sinh 3 check PASS/FAIL: "không có CVE CRITICAL / HIGH / MEDIUM có bản sửa".
   - Severity của check bằng mức đang kiểm.
   - SC chấm bằng đúng công thức và hằng số của Kyverno (`passed/total × 100`, trừ 15 cho mỗi check FAIL Critical và 5 cho mỗi check FAIL High, tối đa 50). Không thêm hằng số mới.
2. **Đếm check.** Người dùng chọn: mọi bộ đếm (`total_findings`, failed, Critical/High trên thẻ, `source_counts`, `total_checks` của miền) chỉ đếm `finding_type=check`. CVE là `finding_type=vulnerability`: vẫn lưu, hiển thị và có recommendation, nhưng không vào điểm và bộ đếm.
3. **Image B:** `nginx:1.30.9-alpine-slim` (image chính thức, bản stable, build lại 2026-12-09), ghim digest `sha256:42e4bf30…`. Thêm `configmap.yaml` để nginx nghe 8080 dưới UID 101 với `readOnlyRootFilesystem`. C giữ `1.24.0`, A giữ `nginx:latest`.
   - Ứng viên đầu tiên `nginxinc/nginx-unprivileged:1.30.6-alpine-slim` bị loại. Job `experiment-images` (Trivy, DB 2026-12-10) còn thấy **4 Critical, 7 High, 10 Medium** có bản sửa, vì repo nginx-unprivileged chưa build lại từ 2026-10-19. B sẽ chỉ đạt khoảng 75.38 (Good).
   - Cùng job: `nginx:latest` của A hôm nay có 0 Critical, 2 High, 5 Medium (A ≈ 17.3, vẫn Poor); `nginx-unprivileged:1.24.0` của C có 6 Critical, 54 High, 61 Medium.
4. **Ngưỡng:** A < 60, B ≥ 90, A < C < B.
   - Không đặt C ∈ [60, 75]: với WS 45 và PC 66.67, C chỉ đạt Fair khi SC ≥ 82.9, điều không thể với image có CVE Critical.

### Các phương án đã trình bày và số tính thử (dữ liệu lab 2026-12-07)
| Công thức SC | A | B (image 1.27.0) | C | B (image sạch) |
|---|---|---|---|---|
| P0 cũ (`passed/total`, CVE là FAIL) | 8.08 | 69.23 Fair | 34.49 | 100 |
| P1 trừ điểm, Trivy ra khỏi mẫu số | 21.92 | 84.62 Good | 49.87 | 100 |
| **P2 check theo image C/H/M** | **31.15** | **75.38 Good** | **40.64** | **100** |
| P2′ check theo image C/H | 29.62 | 78.46 Good | 43.72 | 100 |

- P1 bị trần 50 làm bão hoà: B cũ và C cùng SC 50, còn A dùng `:latest` được 45. Medium không bao giờ bị trừ điểm.
- P2 giữ B ở Excellent khi image mới có thêm vài CVE Medium (3 Medium → 93.85). Điều này quan trọng vì image trôi theo thời gian: `nginx:latest` của A tăng từ 1 CVE (2026-12-04) lên 26 CVE (2026-12-07).

### Thay đổi code
- `FindingType` (`check` | `vulnerability`) trên `UnifiedComplianceFinding` và cột `findings.finding_type` (mặc định `check`).
- `TrivyCollector._image_checks()`:
  - Đếm CVE có `fixedVersion` theo mức.
  - Không phụ thuộc `ignoreUnfixed` của trivy-operator.
  - Report 0 CVE sinh 3 check PASS.
- Aggregator có dedup key riêng cho check. Normalizer có `_normalize_trivy_image_check()` với `finding_id` dạng `TRV-IMG-<LEVEL>-<hash>`. CVE có `finding_type=vulnerability`.
- Scorer: chỉ chấm và đếm check. Bỏ `FAILURE_ONLY_SOURCES`: giờ mọi nguồn báo cả PASS lẫn FAIL, nên Trivy `ok` mà không có check nào cho phạm vi thì miền là `missing` (chặt hơn trước).
- API:
  - `/findings` có tham số `finding_type`; check được sắp trước vulnerability, nên `limit` không cắt mất check.
  - Response finding có thêm `finding_type`.
  - `scan.total_findings` đếm check.
- Plugin:
  - `Finding.finding_type` và `FindingsQuery.finding_type`. Adapter mặc định `check` khi engine cũ không gửi trường này.
  - Bảng findings hiện CVE với trạng thái "CVE" (không chấm), không hiện là FAIL.
- `contract-check.mjs`: findings.json toàn `check` và có check Trivy; thêm kiểm `findings-vulnerability.json`.
- `engine-smoke.sh`: so `total_findings` với `/findings?finding_type=check`; yêu cầu có CVE `vulnerability`.
- `smoke.sh`:
  - Check `thresholds A < 60, B >= 90`.
  - Tách file `findings-<w>-trivy.json` (check) và `findings-<w>-trivy-cves.json` (CVE, lấy đủ mọi trang, sửa lỗi cắt 200/279 của lab trước).
  - `scores-abc.md` có thêm cột CVE.
- CI `validate`: job `experiment-images` (report-only). Trivy quét image A/B/C với `CRITICAL,HIGH,MEDIUM` + `ignore-unfixed` rồi in bảng check P2 vào step summary. Mục đích: biết trước lab image B còn sạch không, và ghi lại độ trôi CVE.

## Kiểm chứng
- `python -m pytest tests/ -q`: **116 passed**.
  - Test mới `tests/test_scorer/test_real_abc.py` (7 test) dùng finding thật A/B/C của lab 2026-12-07, chạy qua collector → normalizer → scorer thật:
    - A 31.15 Poor (SC 75)
    - C 40.64 Poor (SC 20)
    - B image cũ 81.54 Good trên fixture (thiếu 44 CVE Medium vì bị cắt ở 200/279; trên cluster thật là 75.38)
    - B image sạch 100 Excellent
    - B với 3 CVE Medium 93.85 Excellent
    - Ngưỡng A < 60, B ≥ 90, A < C < B
  - Test audit 5.2 (`test_coverage.py`) giữ ý nghĩa:
    - Report 0 CVE là sạch (giờ qua 3 check PASS).
    - Nguồn lỗi là `error`; không có report là `missing`.
    - Thêm test: Trivy ok mà không có check thì là `missing`; CVE không vào điểm hay bộ đếm.
- Fixture mô phỏng `scenario-abc` (CI engine-smoke): A 4.62, C 43.72, B 100; thứ hạng giữ nguyên.
- `validate-local.sh`: yaml, placeholders, sh, terraform, pytest PASS. `yarn tsc` và `yarn contract:build` trong WSL PASS.
- **Chưa kiểm:**
  - `contract-check.mjs` và `engine-smoke.sh` với PostgreSQL thật (chỉ chạy trong CI).
  - Số CVE thật của image B mới (job `experiment-images`, rồi ở lab).
  - Pod B Ready với image alpine-slim, `readOnlyRootFilesystem` và cổng 8080 (audit 5.5, kiểm ở lab).

## Các file đã thay đổi
- `compliance-engine/app/models/finding.py`, `app/collector/{trivy,aggregator}.py`, `app/normalizer/mapper.py`, `app/scorer/{engine,weights}.py`, `app/api/routes/{scan,findings}.py`
- `compliance-engine/tests/test_scorer/{test_coverage,test_real_abc}.py`, `tests/test_collector/{test_fixture_mode,test_source_status}.py`, `tests/fixtures/real_abc_20261207/` (6 file JSON chép từ `docs/evidence/aws/20261207T032825Z-up/` + README)
- `idp-gitops/experiments/workload-b-excellent/deployment.yaml`
- `backstage/plugins/compliance-scorecard/src/api/{ComplianceApi,adapters}.ts`, `src/components/FindingsTable/FindingsTable.tsx`
- `scripts/{smoke,engine-smoke}.sh`, `scripts/contract-check.mjs`, `.github/workflows/validate.yml`
- `compliance-engine/README.md` (mục "Cách chấm điểm"), `README.md` (liên kết)
- `CLAUDE.md`: dòng Scoring. File này bị git ignore nên chỉ sửa ở máy local.

## Ghi chú / Vấn đề còn lại
- **Schema DB đổi** (cột `findings.finding_type`). `create_all` không ALTER bảng có sẵn: DB compose local phải `docker compose down -v`. EKS dựng mới mỗi buổi nên không ảnh hưởng.
- **Mức `info` của Trivy chưa rõ nguồn gốc:** A 26, B 164, C 82, không có `low` nào dù trivy-operator lọc `CRITICAL,HIGH,MEDIUM`. Ở lab cần kiểm `kubectl get vulnerabilityreports -n compliance-test -o json` và đếm `.report.vulnerabilities[].severity`. Check theo image không chấm mức này. Nếu 26 CVE của A thật ra là MEDIUM thì A = 24.0, vẫn Poor.
  - Manh mối (2026-12-10): Trivy CLI với DB mới chấm image của A là 2 High + 5 Medium, không còn mức nào ngoài C/H/M. ~~Giả thuyết: `info` là các CVE mới công bố, lúc lab chưa được NVD/vendor gán mức (UNKNOWN).~~ Vẫn cần kiểm report gốc ở lab. **Đính chính 2026-12-15:** giả thuyết "CVE mới chưa được chấm mức" sai — Trivy 0.70.0 trong CI chấm cùng 7 CVE (13 finding) là 2 High + 5 Medium; trivy-operator dùng Trivy 0.76.1 trả UNKNOWN (lệch phiên bản Trivy không phải nguyên nhân — lỗi ở bước chuyển đổi `io.go#L154` của `trivy-operator` khi `SeveritySource` rỗng; xem `context/2026-12-15_trivy-unknown-severity.md`).
- **Check theo image không phân biệt 1 hay 14 CVE Critical.** Đây là hạn chế cần nêu trong khóa luận.
- Recommendation cho check `TRV-IMG-*` dùng chung bảng rule. Lỗi SC-002 đính YAML không khớp vẫn còn (ngoài phạm vi).
- `merge_duplicates` giữ kết quả xấu nhất giữa ReplicaSet cũ và mới. Nếu report Trivy của ReplicaSet cũ còn sau khi đổi image, check của B có thể FAIL theo image cũ. Lab dựng cluster mới nên B chạy image mới ngay từ đầu.
