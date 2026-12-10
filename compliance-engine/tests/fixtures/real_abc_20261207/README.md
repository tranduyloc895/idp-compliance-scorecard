# Fixture: finding thật của workload A/B/C (lab EKS 2026-12-07)

Sao chép nguyên từ `docs/evidence/aws/20261207T032825Z-up/` (scan 1 của lab ngày 2026-12-07, `aws-up.sh` chạy `smoke.sh`). Đây là response `GET /api/v1/findings?workload=<w>&source=<kyverno|trivy>&limit=200` của engine, nghĩa là finding **đã chuẩn hoá**, không phải report gốc của Kyverno/Trivy.

`tests/test_scorer/test_real_abc.py` dựng lại VulnerabilityReport từ các finding Trivy (CVE, package, version, bản sửa, mức nghiêm trọng) rồi cho chạy qua collector, normalizer và scorer thật.

| Workload | Image | Kyverno | Trivy trong file | Trivy thật (scan 5, `scores-workloads.json`) |
|---|---|---|---|---|
| `workload-a-poor` | `nginx:latest` | 9 | 26 (26 info) | 26 |
| `workload-b-excellent` | `nginxinc/nginx-unprivileged:1.27.0` | 9 | **200 / 279** (14 critical, 57 high, 129 info) | 279 (14 critical, 57 high, 44 medium, 164 info) |
| `workload-c-fair` | `nginxinc/nginx-unprivileged:1.24.0` | 9 | 179 (9 critical, 59 high, 29 medium, 82 info) | 179 |

**File Trivy của B bị cắt** ở `limit=200`. API sắp xếp theo chuỗi severity (`critical < high < info < medium`), nên 79 finding bị thiếu gồm toàn bộ 44 CVE Medium và 35 CVE info. Vì vậy trên fixture, check "không có CVE MEDIUM có bản sửa" của B (image cũ) là PASS, còn trên cluster thật là FAIL. Test ghi rõ cả hai giá trị.

Mức `info` là mức Trivy không thuộc critical/high/medium/low (nhiều khả năng là `UNKNOWN`). Nguồn gốc của mức này cần kiểm trên VulnerabilityReport gốc ở lần lab sau. Check theo image không chấm mức này.
