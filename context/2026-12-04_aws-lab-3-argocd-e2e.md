# Buổi AWS 3: Argo CD sạch (Kyverno Synced) và vòng E2E sửa workload A

**Ngày:** 2026-12-04
**Thành phần:** gitops, compliance-engine, infrastructure, other (scripts)
**Loại:** experiment

## Mô tả
Làm theo `docs/plans/aws-session-3-prompt.md`. Mục tiêu là hai DoD lab 2 còn thiếu: **DoD 3** (mọi Application Synced/Healthy, `smoke.sh` PASS trọn) và **DoD 5** (vòng E2E sửa lỗi qua GitOps).

Phạm vi người dùng chốt đầu buổi:
- Kyverno: timebox 30 phút; nếu chưa sửa được thì ghi là lỗi đã biết và làm tiếp E2E.
- Không gồm trivy `ClientServer`.
- Finding sửa: `KYV-disallow-privilege-escalation-b6bb7733`.

### Giai đoạn A — offline
- **Nguyên nhân thật của Kyverno OutOfSync** tìm được từ snapshot lab 2 và chart render của CI:
  - 11 CRD OutOfSync là **đúng** 11 CRD mà subchart `kyverno-api` render với `annotations: {}`. Các CRD khác của chart không có map rỗng nào.
  - Trên CRD live, managedFields của `argocd-controller` có `f:annotations: {}`.
  - PR #9 mới xử lý `labels`.
  - Docs Argo CD (diff-strategies): từ 3.1, Server-Side Diff được tự dùng cho app có `ServerSideApply=true`. Vì vậy annotation `ServerSideDiff=true` mà kế hoạch đề xuất một mình không sửa được lỗi.
- **PR #11** (`ea94044`):
  - `kyverno-api.annotations` có giá trị thật (giữ `labels`).
  - `compare-options: ServerSideDiff=true` ghi tường minh. Dự phòng `Replace=true` chỉ ghi lại, chưa áp.
  - Check trong `k8s-render-check.sh`: CRD Kyverno không được render ra map rỗng. Thử offline: bắt đúng 11 CRD trên bản render cũ.
- **PR #12** (draft lúc đầu):
  - Workload A thêm `allowPrivilegeEscalation: false`. Vẫn chạy root nên `nginx:latest` Ready.
  - `kyverno-test.yaml`: kỳ vọng của A cho policy này chuyển sang `pass` (27/27).

### Giai đoạn B — EKS
1. `sts`: account 736508008585 `user/idp`, người dùng xác nhận. `aws-up --dry-run`: exit 0, 01 plan 19 add, bỏ qua 02 (PR #10 hoạt động).
2. `aws-up --yes`: 04:49:58 → 05:39:45, exit 0, tính cả smoke.

   | Bước | Mốc |
   |---|---|
   | preflight | 27s |
   | 01-network | 579s (19 add; lab 2: 166s) |
   | 02-cluster-eks | tới 1566s (46 add) |
   | secret | tới 1619s (5 secret) |
   | 22/22 app Synced/Healthy | **05:24:35** (tới 2075s) |
   | SSM URL internal CLB | 05:24:38 (lab 2 chưa tới bước này) |
   | Trivy đủ 3 VulnerabilityReport | 05:38:57 (xếp hàng sau scan job lỗi lock cache) |
   | smoke | PASS 15/15 |

3. **Kyverno:** Synced/Healthy từ 05:21:36, vẫn Synced ở lần reconcile 05:35:40. **DoD 3 đạt**, không cần dùng đến timebox.
4. **Vòng E2E:**
   - **Trước:** scan 2 (valid, 05:39:02), A=8.72 / C=34.49 / B=69.23.
     - A khác lab 2 (4.62): `nginx:latest` đổi digest, từ 3 CVE còn 1, nên SC 15 → 28.33.
   - **Recommendation:** `GET /findings/2800/recommendation`, rule `WS-002`.
     - Route nhận **id DB**, không nhận `finding_id`.
     - Template gộp thêm `runAsNonRoot` và `runAsUser: 1000`, mà hai dòng này làm `nginx:latest` không chạy được. Chỉ áp dòng "Main fix".
   - **PR #12 merge** `3f5f462` (06:04): pod A mới Ready lúc 06:05:12, digest không đổi. PolicyReport của Deployment, RS mới và Pod đều `pass` lúc 06:06:58.
   - **Scan 4:** finding vẫn `fail`, A không đổi. Nguyên nhân: report `fail` của **ReplicaSet cũ** `857d7669b6` (0 replica), cộng với `merge_duplicates()` giữ kết quả xấu nhất. Lỗi engine này chỉ lộ ra sau rollout thật.
   - **PR #13** (`28d3a8a`):
     - Bỏ kết quả ReplicaSet khi cùng `finding_id` đã có kết quả trên Deployment.
     - pytest 107 passed; test mới fail khi chưa có bản sửa.
     - CI build engine `28d3a8a` → GitOps `8529795` → engine Ready lúc 06:18:10.
   - **Scan 5** (valid, 06:19:03): finding **fail → pass**, **A 8.72 → 16.79** (đúng số dự kiến), WS 0 → 15. B/C giữ nguyên tập finding. **DoD 5 đạt.**

### Giai đoạn C
- `aws-down --yes`: 06:21:10 → 06:52:07, **1857s**, exit 0.

  | Bước | Thời gian |
  |---|---|
  | xoá child app | ~6,5 phút (`platform-namespace` chờ namespace `monitoring`, bị PVC của StatefulSet giữ) |
  | LB/PV | 0 còn lại |
  | destroy 02 | 46 resource, ~22 phút (lab 2: 13,5) |
  | destroy 01 | 19 resource, ~1,5 phút |
  | mồ côi | không có |

- Kiểm CLI độc lập (`cli-check-after.txt`): không còn EKS/EC2/VPC/NAT/EIP/ELB/EBS/ENI/log group. Lớp nền còn: 6 ECR, S3 state, role CI, OIDC, 6 SSM (thêm `/idp/backstage/compliance-engine-url`).
- Chi phí lớp tạo-huỷ ≈ $0.71 (~121 phút), cộng KMS và CloudWatch Logs nhỏ.

## Kết quả thực nghiệm (namespace compliance-test, EKS)
| workload | scan 2 (trước) | scan 5 (sau) | WS | SC | PC | Kyverno | Trivy |
|---|---|---|---|---|---|---|---|
| workload-a-poor | 8.72 | **16.79** | 0 → 15 | 28.33 | 0 | 9 | 1 |
| workload-c-fair | 34.49 | 34.49 | 45 | 0 | 66.67 | 9 | 179 |
| workload-b-excellent | 69.23 | 69.23 | 100 | 0 | 100 | 9 | 276 |

Hạ tầng 28.75 (16 check kube-bench) ở cả hai scan. Scan 1 và 3 là scan cấp cluster do engine tự chạy mỗi 30 phút.

## Các file đã thay đổi
- PR #11: `idp-gitops/platform/kyverno/values.yaml`, `idp-gitops/argocd/platform-kyverno-application.yml`, `scripts/k8s-render-check.sh`
- PR #12: `idp-gitops/experiments/workload-a-poor/deployment.yaml`, `idp-gitops/platform/kyverno/tests/kyverno-test.yaml`
- PR #13: `compliance-engine/app/normalizer/mapper.py`, `compliance-engine/tests/test_scorer/test_scopes.py`
- `docs/SETUP.md`, `context/2026-11-15_testable-rebuild-progress.md`, file này
- Evidence: `docs/evidence/aws/20261204T044632Z-up/` (dry-run), `20261204T045000Z-up/` (aws-up + scan 2), `20261204T054500Z-e2e/` (trước/sau, recommendation, digest, timeline), `20261204T060710Z-smoke/` (scan 4), `20261204T061816Z-smoke/` (scan 5), `20261204T062110Z-down/`

## Ghi chú / Vấn đề còn lại
- **Workload A đang ở trạng thái đã sửa** (`allowPrivilegeEscalation: false`). Cần quyết định có revert PR #12 để giữ đối chứng Poor hay không.
- **Recommendation `WS-002`:** template gộp thêm fix của rule khác (`runAsNonRoot`); áp nguyên văn thì `nginx:latest` không chạy. Nên tách template theo rule.
- **Route recommendation** nhận id DB, không nhận `finding_id`. Client (Backstage plugin) cần dùng `id`.
- **`nginx:latest` là tag mutable:** điểm SC của A đổi giữa các buổi lab (lab 2: 3 CVE, lab 3: 1 CVE). Muốn so sánh giữa các buổi thì nên pin digest.
- **trivy `Standalone`:** vẫn tranh lock cache và bị OOMKilled ở pod nhiều container, làm VulnerabilityReport của A/B/C đến chậm (~14 phút). Ngoài phạm vi buổi này.
- **01-network** lần này mất 579s (lab 2: 166s). Chưa rõ nguyên nhân, có thể do NAT gateway tạo chậm.
