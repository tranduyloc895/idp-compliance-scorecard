# Nâng version chart platform cho K8s 1.35 và kiểm image upstream trong CI

**Ngày:** 2026-11-30
**Thành phần:** gitops, infrastructure, other (CI)
**Loại:** fix

## Mô tả
Sửa lỗi 1 và 2 tìm được ở lần dựng EKS đầu tiên (`context/2026-11-16_aws-lab-1-eks-first-run.md`): Argo CD v2.9 không diff được trường `.status.terminatingReplicas` của K8s ≥ 1.33, và Kyverno 3.2.6 dùng image `bitnami/kubectl:1.28.5` đã bị xoá. Các chart 2024 còn lại được nâng cùng lúc vì Argo CD cũ đã che lỗi của chúng.

Cách chọn version: đọc `index.yaml` của từng Helm repo, lấy bản stable mới nhất **ra trước 2026-11-16** (≥ 2 tuần), đối chiếu `kubeVersion` và release trên GitHub. Argo CD chọn dòng 3.5 (bản vá cuối của 3.5 trước mốc), không lấy 3.6 vừa ra.

| Chart | Cũ | Mới | App | Ngày chart |
|---|---|---|---|---|
| argo-cd (Terraform `argocd_chart_version`) | 5.51.4 | 10.11.7 | v3.5.7 | 2026-11-03 |
| argocd-apps (`argocd_apps_chart_version`) | 2.0.2 | 2.0.8 | — | 2026-11-09 |
| kyverno | 3.2.6 | 3.9.2 | v1.19.2 | 2026-10-20 (release) |
| trivy-operator | 0.24.1 | 0.38.1 | 0.36.1 | 2026-10-29 |
| kube-prometheus-stack | 58.0.0 | 93.3.0 | operator v0.95.2 | 2026-11-13 |
| loki | 6.6.0 | 7.6.0 | 3.6.x | 2026-11-10 |
| promtail | 6.16.0 | 6.17.1 | 3.5.1 | 2025-10-31 (chart **deprecated**, bản cuối) |
| metrics-server | 3.12.2 | 3.14.0 | 0.9.0 | 2026-08-19 |
| cluster-autoscaler | 9.37.0 | 9.59.0 | 1.35.0 (khớp K8s 1.35) | 2026-07-21 |

CI:
- kubeconform dùng schema K8s **1.35.0** (trước là 1.31.0; yannh/kubernetes-json-schema đã có 1.35).
- Kyverno CLI trong job `kyverno-policies`: v1.12.5 → **v1.19.2** (khớp controller).
- Bước "third-party images exist" quét cả **chart upstream đã render** (trước chỉ quét manifest của repo → bỏ sót `bitnami/kubectl`). Image lấy theo cấu trúc (containers/initContainers/ephemeralContainers của workload, `spec.image` của Prometheus/Alertmanager), có fallback `docker buildx imagetools inspect` vì `docker manifest inspect` báo sai với `ecr-public.aws.com` (redis của argo-cd 10.x; kiểm bằng registry API: manifest 200).

## Các file đã thay đổi
- `idp-gitops/argocd/platform-{kyverno,trivy-operator,kps,loki,promtail,metrics-server,cluster-autoscaler}-application.yml`
- `infrastructure/02-cluster-eks/variables.tf`
- `.github/workflows/validate.yml`, `scripts/k8s-render-check.sh`

## Ghi chú / Vấn đề còn lại
- Kiểm chứng: `validate-local.sh` PASS; CI validate **14/14 pass** (run 46341450394): helm template 9 chart upstream với values của repo, kubeconform 1.35 (303 resource upstream, 278 valid, 25 bỏ qua do thiếu schema CRD; 88/88 manifest repo), `kyverno test` 8 policy × A/B/C với CLI 1.19.2, 40 image tồn tại.
- **Chưa kiểm chứng trên cluster**: hành vi Argo CD 3.5 với `terminatingReplicas`, Kyverno 1.19 trên K8s 1.35, trivy-operator 0.36 sinh VulnerabilityReport, values loki 7 / kps 93 khi chạy thật. Kyverno 1.19 vẫn nhận `ClusterPolicy kyverno.io/v1` (test CLI pass) nhưng loại này đã deprecated so với ValidatingPolicy.
- Promtail đã deprecated (Grafana khuyến nghị Alloy); giữ 6.17.1 cho lab.
- Chưa làm (bước tiếp theo trên cùng branch `fix/aws-lab-4`): thiếu CPU request + autoscaler không scale (lỗi 3), internal CLB không được tạo (lỗi 6), 2 điểm của `aws-down.sh` (lỗi 7, 8).
