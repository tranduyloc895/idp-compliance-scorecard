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

## Sau khi sửa — lần 1 (scan 4): bản sửa bị che
- **PR #12 merge `3f5f462` lúc 06:04:27Z** (người dùng đồng ý).
  - 06:04:52: hard-refresh app `experiments`.
  - 06:05:10: Synced/Healthy ở revision mới.
  - 06:05:12: pod A mới `workload-a-poor-5c7d775d9-9chkz` Ready (`sync-timeline.txt`).
- **Digest không đổi:** `nginx@sha256:6a3df739…` (`after-pod-image-a.tsv`). SC của A vì vậy không bị ảnh hưởng.
- **Report lúc 06:06:58** (`after-policyreports.tsv`, `after-vulnerabilityreports.txt`):
  - `disallow-privilege-escalation = pass` trên Deployment, ReplicaSet mới `5c7d775d9` và Pod mới.
  - Có VulnerabilityReport cho ReplicaSet mới; report của ReplicaSet cũ đã bị thay.
- **Scan 4** (`../20261204T060710Z-smoke/`): `valid=true`, smoke PASS 15/15. Nhưng điểm A/B/C **không đổi** và finding **vẫn `fail`** (`compare-before-after.md`).
- **Nguyên nhân:**
  - Finding `fail` có `resource_name = workload-a-poor-857d7669b6`. Đó là ReplicaSet **cũ**: 0 replica, Kubernetes giữ lại để rollback, Kyverno vẫn giữ report `fail` của nó.
  - `merge_duplicates()` quy ReplicaSet đó về Deployment A và giữ kết quả xấu nhất.
  - Đây là lỗi của engine (5.3), không phải của bản sửa manifest. Đang sửa ở PR #13.
- Scan 3 không do script của buổi này tạo, cần kiểm nguồn gốc.

## Sau khi sửa — lần 2 (scan 5): đạt
- **PR #13 merge `28d3a8a` lúc 06:14:45Z** (người dùng đồng ý): engine bỏ kết quả ReplicaSet khi đã có kết quả trên Deployment.
  - CI `compliance-engine` build, Trivy gate, push → GitOps `8529795` (`newTag: 28d3a8a`).
  - 06:18:10: engine `compliance-engine@sha256:a583f039…` Ready (`engine-image-after-fix.tsv`, `sync-timeline.txt`).
- **Scan 5** (`../20261204T061816Z-smoke/`): `valid=true`, 06:19:03Z, smoke PASS 15/15. Bảng đầy đủ ở `compare-scan2-scan5.md`.

  | workload | scan 2 | scan 5 | Δ | WS | SC | PC |
  |---|---|---|---|---|---|---|
  | workload-a-poor | 8.72 | **16.79** | +8.07 | 0 → 15 | 28.33 → 28.33 | 0 → 0 |
  | workload-c-fair | 34.49 | 34.49 | 0 | 45 | 0 | 66.67 |
  | workload-b-excellent | 69.23 | 69.23 | 0 | 100 | 0 | 100 |

- `KYV-disallow-privilege-escalation-b6bb7733`: `fail` → **`pass`**. Đây là finding duy nhất đổi trạng thái.
- Số finding theo nguồn của A không đổi: Kyverno 9, Trivy 1.
- B và C: tập (finding_id, trạng thái) giống hệt trước/sau.
- Điểm A đúng bằng số dự kiến (16.79), vì digest `nginx:latest` không đổi.
- Hạ tầng 28.75 ở cả hai scan.

## Kết luận
Vòng E2E đạt. Luồng đầy đủ: recommendation → sửa manifest qua GitOps → Argo CD sync → PolicyReport cập nhật → scan lại → finding chuyển `pass` và điểm A tăng.

Vòng này cũng phát hiện và sửa một lỗi engine chỉ lộ ra sau rollout thật: report của ReplicaSet cũ che bản sửa (PR #13).
