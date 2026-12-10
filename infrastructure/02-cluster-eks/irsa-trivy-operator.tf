# ============================================================
# IRSA (IAM Role for Service Account) cho Trivy Operator
# ------------------------------------------------------------
# Tại sao cần?
#   trivy-operator chạy Standalone + `trivy image`: scan job tự kéo manifest và
#   layer của image từ registry. Node có quyền ECR (kubelet dùng node role) nhưng
#   pod scan thì không, nên mọi image ECR private (retail-store/*, image tự build
#   của workload B, image addon EKS) trả 401 Unauthorized và không có
#   VulnerabilityReport (lab 2026-12-10, docs/evidence/aws/20261210T041850Z-up/
#   trivy-diagnosis.txt). Supply Chain của các workload đó vì vậy bị "missing".
#
# Cơ chế:
#   - Role chỉ có AmazonEC2ContainerRegistryReadOnly (đọc/kéo image, không đẩy).
#   - Terraform tạo namespace trivy-system và ServiceAccount trivy-operator có
#     annotation role ARN (như cluster-autoscaler, audit #8: GitOps không ghi cứng
#     account id). Chart trong idp-gitops/platform/trivy-operator dùng
#     serviceAccount.create=false + name này; scan job chạy bằng cùng SA và Trivy
#     tự lấy token ECR qua AWS SDK (web identity).
#   - Argo CD app có CreateNamespace=true: namespace đã có thì để nguyên.
#
# Cluster đang chạy (namespace do Argo tạo trước): import trước khi apply
#   terraform import kubernetes_namespace_v1.trivy_system trivy-system
# ============================================================

module "trivy_operator_irsa" {
  source  = "terraform-aws-modules/iam/aws//modules/iam-role-for-service-accounts-eks"
  version = "~> 5.39"

  role_name = "${var.cluster_name}-trivy-operator"
  role_policy_arns = {
    ecr_read = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
  }

  oidc_providers = {
    main = {
      provider_arn               = module.eks.oidc_provider_arn
      namespace_service_accounts = ["trivy-system:trivy-operator"]
    }
  }
}

resource "kubernetes_namespace_v1" "trivy_system" {
  metadata {
    name = "trivy-system"
  }

  depends_on = [module.eks]
}

resource "kubernetes_service_account_v1" "trivy_operator" {
  metadata {
    name      = "trivy-operator"
    namespace = kubernetes_namespace_v1.trivy_system.metadata[0].name
    annotations = {
      "eks.amazonaws.com/role-arn" = module.trivy_operator_irsa.iam_role_arn
    }
    labels = {
      "app.kubernetes.io/managed-by" = "terraform"
    }
  }
}
