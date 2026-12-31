# IDP tối giản trên Amazon EKS với Compliance Scorecard

Mã nguồn và dữ liệu thực nghiệm của khóa luận **"Thiết kế và xây dựng nền tảng phát triển nội bộ tối giản trên Amazon EKS với GitOps, điểm tuân thủ liên tục và khuyến nghị khắc phục bằng AI cho workload Kubernetes"** (Trường Đại học Công nghệ Thông tin, ĐHQG TP.HCM).

Nền tảng gồm cổng Backstage để tra cứu và tự tạo service, pipeline GitOps với GitHub Actions và Argo CD, và Compliance Engine: đọc kết quả của Kyverno, Trivy Operator và kube-bench, chấm điểm trên bốn miền, đề xuất bản vá bằng tập luật hoặc bằng Gemini.

## Kiến trúc

| Lớp | Thành phần |
|---|---|
| Trải nghiệm | Backstage (EC2, đăng nhập GitHub), Golden Path Template, Compliance Dashboard |
| Phân phối | GitHub Actions → Amazon ECR → Argo CD (App of Apps), Compliance Engine (FastAPI, PostgreSQL, Redis, Gemini API) |
| Thực thi | Amazon EKS 1.35, Kyverno (8 policy, chế độ Audit), Trivy Operator, kube-bench, Prometheus, Grafana, Loki |
| Hạ tầng | VPC, EC2, IAM OIDC, SSM Parameter Store, Terraform |

## Cấu trúc repo

```
infrastructure/      Terraform: 00-bootstrap, 01-network, 02-cluster-eks, 03-ecr, 04-oidc, 05-backstage-ec2
idp-gitops/          Argo CD Applications, Helm values, chart dùng chung, add-on nền tảng, workload đối chứng A/B/C
idp-microservices/   Retail Store: UI, Cart, Orders (Java), Catalog (Go), Checkout (NestJS); golden/ cho service từ Golden Path
compliance-engine/   Collector → Normalizer → Scorer → Recommender, REST API, test
backstage/           Portal, plugin compliance-scorecard, Golden Path Template
scripts/             Dựng, kiểm tra và hủy cụm; kiểm tra tĩnh; e2e
.github/workflows/   validate (mọi push và PR), ci-* (build, quét Trivy, đẩy ECR, ghi tag GitOps)
docs/                Hướng dẫn, kế hoạch từng buổi, bằng chứng thực nghiệm (docs/evidence)
context/             Nhật ký thay đổi
```

## Bắt đầu từ đâu

- [docs/SETUP.md](docs/SETUP.md): dựng và hủy toàn bộ hệ thống, chi phí, lỗi thường gặp.
- [compliance-engine/README.md](compliance-engine/README.md): cách chấm điểm, API, số liệu Prometheus.
- [backstage/README.md](backstage/README.md): portal, plugin, chạy thử tại máy.
- [idp-gitops/platform/monitoring/README.md](idp-gitops/platform/monitoring/README.md): giám sát và cảnh báo.
- [docs/evidence/](docs/evidence/): kết quả đo của từng buổi thực nghiệm trên AWS và các phép đo bản vá.
- [docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md](docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md): danh sách vấn đề lúc bắt đầu (02/11/2026). Phần lớn đã xử lý; xem trạng thái trong `context/`.

## Kiểm tra tại máy

```bash
cd compliance-engine && python -m pytest tests/ -q     # Python ≥ 3.12
bash scripts/validate-local.sh                         # YAML, shell, Terraform, pytest, tsc
```

Không cần tài khoản AWS cho hai lệnh trên. Cụm EKS chỉ được dựng khi thực nghiệm rồi hủy ngay.

## Nguồn kế thừa

Năm service trong `idp-microservices/src` là ứng dụng mẫu [AWS Containers Retail Sample](https://github.com/aws-containers/retail-store-sample-app) phiên bản 1.4.1; dự án giữ nguyên nghiệp vụ và chỉ chỉnh Dockerfile. Tám policy Kyverno chỉnh từ thư viện mẫu của Kyverno. Backstage, Argo CD, Kyverno, Trivy Operator, kube-bench, Prometheus, Grafana và Loki là phần mềm mã nguồn mở của bên thứ ba.
