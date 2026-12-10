# IDP Platform — Minimal Internal Developer Platform on Amazon EKS

> **Đề tài:** Thiết kế và triển khai Internal Developer Platform tối giản trên Amazon EKS theo mô hình GitOps tích hợp Continuous Compliance Scorecard và hỗ trợ khuyến nghị khắc phục bằng AI cho Kubernetes Workloads

## Cấu trúc repo

```
idp-platform/
├── infrastructure/          # Terraform IaC (VPC, EKS, ECR)
│   ├── 01-network/
│   ├── 02-cluster-eks/
│   └── 03-ecr/
├── idp-gitops/              # GitOps repo — ArgoCD source of truth
│   ├── argocd/              # App-of-Apps definitions
│   ├── apps/                # Per-service Helm values
│   ├── charts/              # Shared Helm chart
│   └── platform/            # Add-ons (monitoring, kyverno, trivy...)
├── idp-microservices/       # Application source code (5 services)
│   ├── .github/workflows/   # GitHub Actions CI pipelines
│   └── src/                 # Java, Go, NestJS source
├── backstage/               # Backstage IDP portal (EC2-hosted)
├── compliance-engine/       # Python/FastAPI Compliance Scorecard engine
├── context/                 # Nhật ký thay đổi (change log) do AI ghi
└── docs/                    # Tài liệu: setup, audit, hướng dẫn graphify
```

## Tài liệu

- 👉 [**docs/SETUP.md**](docs/SETUP.md): hướng dẫn chi tiết từng bước setup toàn bộ dự án.
- [docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md](docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md): context dự án và các điểm SETUP.md chưa khớp với code. Nên đọc trước khi làm theo SETUP.md.
- [compliance-engine/README.md](compliance-engine/README.md#cách-chấm-điểm): cách chấm điểm (4 miền, check và vulnerability, check theo image cho Supply Chain, ngưỡng A/B/C).
- [docs/GRAPHIFY.md](docs/GRAPHIFY.md): dùng knowledge graph (graphify) để nắm context dự án và lên plan với AI.

## Tech Stack

| Layer | Technology |
|---|---|
| Cloud | AWS (`us-east-1`) |
| Kubernetes | Amazon EKS 1.31 |
| IaC | Terraform |
| GitOps | Argo CD |
| CI | GitHub Actions |
| Registry | Amazon ECR |
| Portal | Backstage (on EC2) |
| Policy | Kyverno |
| Scan | Trivy Operator |
| Compliance | kube-bench + custom engine |
| Compliance API | FastAPI + PostgreSQL |
| AI | Gemini/OpenAI API |
| Monitoring | Prometheus + Grafana + Loki |

## Kiến trúc (PE-RM 4-Layer)

```
Experience:    Backstage Portal | Software Templates | Compliance Dashboard
Delivery:      GitHub Actions   | Argo CD (GitOps)   | Compliance Engine
Runtime:       Amazon EKS       | Kyverno            | Trivy Operator
Infrastructure: AWS VPC/EC2/IAM | Terraform          | Amazon ECR
```
