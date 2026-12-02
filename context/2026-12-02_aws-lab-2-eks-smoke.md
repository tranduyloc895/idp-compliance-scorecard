# Buổi AWS 2: smoke đầu tiên trên EKS — điểm A/B/C thật; Kyverno OutOfSync chưa sửa

**Ngày:** 2026-12-02
**Thành phần:** infrastructure, gitops, compliance-engine, other (scripts)
**Loại:** experiment

## Mô tả
Giai đoạn B và C của `docs/plans/aws-session-2-prompt.md`. Phạm vi không gồm Backstage. Giai đoạn A (audit 5.2/5.3) ở `context/2026-12-02_score-semantics-5-2-5-3.md`.

### Trình tự
1. `aws sts get-caller-identity`: account 736508008585, `user/idp`; người dùng xác nhận.
2. `aws-up.sh --dry-run`: preflight pass (6 image, engine `e3d6445`), 01 plan 19 add. Exit 1 ở plan 02 do bug dry-run (state rỗng), đã sửa ở PR #10.
3. `aws-up.sh --yes` (02:03 UTC):

   | Bước | Thời gian |
   |---|---|
   | preflight | 21s |
   | 01-network | 166s (19 add) |
   | 02-cluster-eks | 1233s tính từ đầu (~17,5m, 46 add) |
   | k8s-secrets | 65s (5 secret) |
   | Argo CD | 21/22 app Synced/Healthy sau ~8 phút |

   Timeout lúc 03:05 vì `platform-kyverno` OutOfSync (exit 1, có diagnostics).
4. Sửa trong lúc cluster chạy (người dùng đồng ý merge từng PR):
   - **PR #8:** `ignoreDifferences /metadata/labels` cho CRD (không có tác dụng) và khai báo finalizer PreDelete (`root` hết OutOfSync).
   - **PR #9:** `kyverno-api.labels` đưa label lên CRD live, nhưng `platform-kyverno` vẫn OutOfSync.
5. `smoke.sh` (03:07): **mọi check PASS trừ "mọi app Synced/Healthy"**.
6. Lỗi Kyverno vượt mốc 45 phút. Người dùng chọn **aws-down ngay, sửa offline** (không làm vòng E2E DoD 5 trong buổi này).
7. Chụp evidence trước khi huỷ (`20261202T033500Z-snapshot/`: CRD live kèm managedFields, Application, log controller, cấu hình Argo CD).
8. `aws-down.sh --yes` (03:37–03:55, **1106s**, exit 0):

   | Bước | Thời gian |
   |---|---|
   | xoá 17 child app | 2,5 phút |
   | root | 5s (thứ tự mới lần đầu chạy thật: OK) |
   | LB/PV | 0 còn lại |
   | destroy 02 | 46 resource, ~13,5 phút |
   | destroy 01 | 19 resource, ~1,5 phút |
   | mồ côi | không có |

   Kiểm thêm bằng CLI: không còn EKS/EC2/VPC/NAT/EIP/ELB/EBS/ENI/log group; lớp nền còn nguyên (6 ECR, 5 SSM, role CI, S3 state).

### Kết quả thực nghiệm (scan 3, namespace compliance-test, đo thật trên EKS 1.35.9)
| workload | image | điểm | class | WS | SC | PC | Kyverno | Trivy CVE |
|---|---|---|---|---|---|---|---|---|
| workload-a-poor | nginx:latest | **4.62** | poor | 0 | 15 | 0 | 9 | 3 |
| workload-c-fair | nginx-unprivileged:1.24.0 | **34.49** | poor | 45 | 0 | 66.67 | 9 | 179 |
| workload-b-excellent | nginx-unprivileged:1.27.0 | **69.23** | fair | 100 | 0 | 100 | 9 | 276 |

- Scan 3 `valid=true` (kyverno/trivy/kube-bench đều `ok`). Thứ hạng **A < C < B** đúng kỳ vọng.
- **B chỉ đạt Fair, không Excellent:** image 1.27.0 có 276 CVE, kéo SC về 0. Ngược lại, `nginx:latest` (A) chỉ có 3 CVE vì base image mới hơn. Kết quả ghi đúng như đo, không ép theo kỳ vọng.
- Điểm hạ tầng 28.75 (poor) từ 16 check kube-bench (EKS benchmark). Điểm namespace 24.7.
- Rule recommendation cho finding Kyverno FAIL của workload A: PASS.
- Image digest: `docs/evidence/aws/20261202T030757Z-smoke/image-digests.tsv`. Engine `compliance-engine@sha256:db50338b…` (tag `e3d6445`).

### Kiểm chứng trên EKS các bản sửa offline trước đó
- Argo CD 3.5.7: không còn `ComparisonError terminatingReplicas`.
- Kyverno 3.9.2: không còn ImagePullBackOff `bitnami/kubectl`; PolicyReport sinh đủ (9 trong compliance-test).
- CPU cỡ lab: request 3008m/3860m (78%), không pod Pending; cluster-autoscaler báo `No unschedulable pods`.
- trivy-operator 0.36: có VulnerabilityReport (A/B/C mỗi workload 1), nhưng scan job lỗi lock cache (19 lần) và OOMKilled (3 lần) ở pod nhiều container.
- Workload B (probe cổng 8080, audit 5.5): Running 1/1, Ready.
- Internal CLB: không kiểm lần này (`aws-up` dừng trước bước ghi SSM).
- `aws-down` xoá child trước root: hoạt động; không còn kẹt 900s.

## Các file đã thay đổi
- PR #8 (`d3be6dc`), PR #9 (`1a84592`): `idp-gitops/argocd/platform-kyverno-application.yml`, `idp-gitops/platform/kyverno/values.yaml`
- PR #10 (chưa merge): `scripts/lib.sh`, `scripts/aws-up.sh`
- `docs/SETUP.md` (Troubleshooting, thời gian, chi phí thật)
- `docs/evidence/aws/20261202T015843Z-up/` (dry-run), `20261202T020328Z-up/` (aws-up + diagnostics), `20261202T030757Z-smoke/`, `20261202T033500Z-snapshot/`, `20261202T033716Z-down/`, `20261202T035652Z-up/` (dry-run trên branch PR #10)
- `context/2026-11-15_testable-rebuild-progress.md`, file này

## Ghi chú / Vấn đề còn lại
- **Kyverno OutOfSync (chưa sửa).** Controller đánh dấu 11 CRD `policies.kyverno.io` OutOfSync trong khi `argocd app diff --core` (client-side) rỗng, cả trước lẫn sau khi có label.
  - Nghi vấn: diff structured-merge của ServerSideApply (quyền sở hữu field) khác diff client-side.
  - Hướng tiếp theo, kiểm offline/CI trước:
    1. Thêm annotation `argocd.argoproj.io/compare-options: ServerSideDiff=true` cho Application.
    2. Hoặc bỏ `ServerSideApply` cho các CRD này (`Replace=true` theo gợi ý trong values của chart).
  - Dữ liệu ở `20261202T033500Z-snapshot/`.
- **DoD chưa đạt trong buổi này:** DoD 3 (1 app OutOfSync) và DoD 5 (vòng E2E sửa workload A, chưa làm).
- trivy `Standalone` tranh lock cache: cân nhắc `ClientServer`.
- Chi phí lớp tạo-huỷ ước tính ≈ $0.65 (~111 phút), cộng KMS và CloudWatch Logs nhỏ.
