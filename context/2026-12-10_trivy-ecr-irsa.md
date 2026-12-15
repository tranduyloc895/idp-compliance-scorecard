# Trivy Operator quét được image ECR private (IRSA ECR read-only)

**Ngày:** 2026-12-10
**Thành phần:** infrastructure, gitops
**Loại:** fix, experiment

## Mô tả

Lab EKS 2026-12-10 (`aws-up.sh --yes --with-backstage`, code `main` `01b8c34`) cho smoke FAIL ở `VulnerabilityReport >= 3 in compliance-test`: chỉ A và C có report. Workload B (image tự build, phương án 1a) không có report, nên miền Supply Chain của B là `missing`, scan B `valid=False` và coverage 0.69. Điểm 100 của B lúc đó không dùng được, dù thứ hạng và ngưỡng vẫn PASS.

Nguyên nhân: trivy-operator chạy `trivy.mode: Standalone` với `trivy.command: image`, nên scan job tự kéo manifest và layer từ registry. Pod scan không có credentials AWS. Log operator ghi `GET https://<account-id>.dkr.ecr.us-east-1.amazonaws.com/v2/retail-store/workload-b-excellent/manifests/sha256:...: unexpected status code 401 Unauthorized`. Pod B vẫn chạy bình thường vì kubelet kéo image bằng node role.

Lỗi này có từ trước, không phải do phương án 1a. **Trước đây chưa image ECR private nào được quét:** 5 service Retail Store, `compliance-engine`, và các image add-on EKS (kube-proxy, vpc-cni, coredns, ebs-csi, network-policy-agent). Supply Chain của các workload này vì vậy chưa bao giờ có dữ liệu Trivy trên cluster. Phương án 1a chỉ làm lỗi lộ ra trên A/B/C.

Sửa (PR #21, squash `c0db224`):

- `infrastructure/02-cluster-eks/irsa-trivy-operator.tf`:
  - IRSA role `${cluster_name}-trivy-operator`, chỉ có `AmazonEC2ContainerRegistryReadOnly`.
  - Terraform tạo namespace `trivy-system` và SA `trivy-operator`, có annotation `eks.amazonaws.com/role-arn`. Đây là cùng mẫu với cluster-autoscaler, nên GitOps không ghi account id (audit #8).
- `idp-gitops/platform/trivy-operator/values.yaml`:
  - `serviceAccount.create: false` và `serviceAccount.name: trivy-operator`.
  - `trivyOperator.scanJobAutomountServiceAccountToken: true`.
  - Scan job dùng SA của operator, nên Trivy lấy token ECR qua web identity.
- `idp-gitops/experiments/workload-b-excellent/deployment.yaml`: ghi chú `MANAGED BY CI`.
  - `scripts/check-placeholders.sh` báo account id ở dòng image do `ci-workload-b.yml` ghi.
  - Commit bot `ae13203` có `[skip ci]`, nên `validate` trên `main` không bắt được.
  - PR #21 sẽ fail nếu không sửa luôn.

## Kiểm

- `validate-local.sh`: yaml, placeholders, sh, terraform, pytest PASS. tsc FAIL chỉ vì máy không có `backstage/node_modules`; Backstage không đổi. CI PR #21: 34/34 check xanh.
- `terraform plan` 02 trên cluster đang chạy: 4 add/0/0.
- Áp dụng lên cluster đang chạy (dựng trước PR):
  1. `terraform import kubernetes_namespace_v1.trivy_system trivy-system`.
  2. Apply 02 lần 1:
     - Tạo được role và attachment.
     - Lỗi `serviceaccounts "trivy-operator" already exists`, vì SA do chart Helm tạo.
  3. Merge PR #21; Argo CD sync `c0db224` và prune SA của chart.
  4. Apply lần 2: 1 added.
  5. `rollout restart` trivy-operator; pod có `AWS_ROLE_ARN` và `AWS_WEB_IDENTITY_TOKEN_FILE`.
- Cluster dựng mới bằng `aws-up` không cần các bước này: Terraform tạo namespace và SA trước khi Argo CD cài chart.
- Kết quả trên EKS:
  - 0 lỗi 401 sau khi restart; VulnerabilityReport toàn cluster tăng 34 → 48.
  - B có report sau khoảng 7 phút, 0 CVE.
  - `smoke.sh` **PASS toàn bộ**, scan 5 `valid`:

    | Workload | Điểm | Nhóm | Chi tiết |
    |---|---|---|---|
    | A | 31.15 | Poor | |
    | B | 100 | Excellent | WS/SC/PC = 100, coverage 1.0 |
    | C | 40.64 | Poor | |

  - Dashboard trên EC2 hiện B `SC 100`.
  - Evidence: `docs/evidence/aws/20261210T062126Z-smoke/` (`trivy-after-irsa.txt`, `screenshots/`).
- Chẩn đoán trước khi sửa: `docs/evidence/aws/20261210T041850Z-up/trivy-diagnosis.txt`.

## Các file đã thay đổi

- `infrastructure/02-cluster-eks/irsa-trivy-operator.tf` (mới)
- `infrastructure/02-cluster-eks/outputs.tf` (output `trivy_operator_iam_role_arn`)
- `idp-gitops/platform/trivy-operator/values.yaml`
- `idp-gitops/experiments/workload-b-excellent/deployment.yaml` (comment)
- `docs/SETUP.md`:
  - Điều kiện PASS của smoke và ngưỡng điểm.
  - 3 dòng Troubleshooting mới.
  - Dòng 429 ghi đã sửa ở PR #20.
- `context/2026-11-15_testable-rebuild-progress.md` (nhật ký lệnh)

## Ghi chú / Vấn đề còn lại

- **Trivy đã quét được image ECR, nhưng chưa có miền nào chấm các image của dự án.** Kết quả lúc 06:24 (chỉ đếm CVE có bản sửa, theo mức):

  | Image | Critical | High | Medium |
  |---|---|---|---|
  | `cart` | 10 | 38 | 48 |
  | `orders` | 10 | 46 | 59 |
  | `ui` | 9 | 40 | 123 |
  | `catalog` | 1 | 8 | 4 |
  | Add-on EKS | 0 | 3–9 | có |

  Lúc đó `checkout` và `compliance-engine` chưa có report vì scan job còn xếp hàng. Supply Chain của namespace `retail-store` và điểm toàn cluster sẽ giảm so với các lab trước. Điều này đúng với thực tế: 5 service đang chạy Trivy ở chế độ report-only (`trivy_gate: false`).
- Mức `info`: A (`nginx:latest`) có 13 CVE, đều `UNKNOWN` ~~vì là CVE mới công bố chưa được chấm mức~~, nên cả 3 check Critical/High/Medium của A đều PASS và SC của A = 75. Điểm của A vẫn < 60 nhờ WS và PC. Có nên tính `UNKNOWN` hay không là quyết định về công thức, để người dùng chốt. **Đính chính 2026-12-15:** kết luận "CVE mới chưa được chấm mức" sai — Trivy 0.70.0 trong CI chấm cùng 7 CVE (13 finding) là 2 High + 5 Medium; trivy-operator dùng Trivy 0.76.1 trả UNKNOWN (lệch phiên bản Trivy không phải nguyên nhân — lỗi ở bước chuyển đổi `io.go#L154` của `trivy-operator` khi `SeveritySource` rỗng; xem `context/2026-12-15_trivy-unknown-severity.md`).
- Log `retry` của collector (PR #20) chưa được quan sát vì lab này không gặp 429.
