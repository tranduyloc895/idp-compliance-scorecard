# Vòng E2E lab 3 — sửa workload A qua GitOps (DoD 5 lab 2)

## Trước khi sửa
- **Scan trước:** `scan_id=2`, namespace `compliance-test`, `valid=true`, lúc 2026-12-04T05:39:02Z. Đây là smoke trong `aws-up`; evidence ở `../20261204T045000Z-up/`.
- **Điểm theo workload (scan 2):**

  | workload | điểm | class | WS | SC | PC | Kyverno | Trivy |
  |---|---|---|---|---|---|---|---|
  | workload-a-poor | 8.72 | poor | 0 | 28.33 | 0 | 9 | 1 |
  | workload-c-fair | 34.49 | poor | 45 | 0 | 66.67 | 9 | 179 |
  | workload-b-excellent | 69.23 | fair | 100 | 0 | 100 | 9 | 276 |

- **Finding chọn sửa:** `KYV-disallow-privilege-escalation-b6bb7733`, HIGH, workload_security, `fail`. Id DB trong scan 2 là 2800.
- **Recommendation:** `recommendation-KYV-disallow-privilege-escalation-b6bb7733.json`, gọi `GET /api/v1/findings/2800/recommendation`.
  - Kết quả: `rule_based`, `WS-002`, CIS 5.2.5.
  - Route nhận id DB (int), không nhận `finding_id`.
  - Template gộp thêm `runAsNonRoot: true` + `runAsUser: 1000`. Hai dòng này làm `nginx:latest` (chạy root, bind cổng 80) không chạy được. Vì vậy chỉ áp dòng `# <-- Main fix` (`allowPrivilegeEscalation: false`).
- **Image A trước khi sửa:** `before-pod-image-a.tsv` (`nginx@sha256:6a3df739…`).
  - Tag `latest` là mutable. Lab 2 cùng tag nhưng có 3 CVE; lần này có 1.
  - Vì vậy phải so digest trước/sau để tách thay đổi SC khỏi bản sửa.
- **Trạng thái trước khi sửa:** `before-findings-workload-a-poor.json`, `before-workloads.json`, `before-deployment-workload-a-poor.yaml`, `before-policyreports.tsv` (timestamp và resourceVersion của PolicyReport).

## Dự kiến
Số tính trước theo công thức scorer, không phải kết quả đo:
- WS của A: 0 → 15 (pass 1/4 = 25, trừ 2 HIGH × 5).
- Nếu digest không đổi: A = (15·35 + 28.33·20 + 0·10) / 65 ≈ **16.79**.
- B và C không đổi.
