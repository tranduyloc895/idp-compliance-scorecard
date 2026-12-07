terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.95.0"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.23.0"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.10.0"
    }
  }

  # Backend S3 cấu hình một phần: bucket truyền lúc init
  #   terraform init -backend-config="bucket=$TF_STATE_BUCKET"
  # (scripts/lib.sh tự làm việc này). Một bucket duy nhất cho mọi module.
  backend "s3" {
    key          = "02-cluster-eks/terraform.tfstate"
    region       = "us-east-1"
    use_lockfile = true
    encrypt      = true
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "Terraform"
      Layer       = "lab"
    }
  }
}

# Token EKS lấy bằng exec mỗi lần provider cần gọi API, không dùng
# data "aws_eks_cluster_auth": data source đó được đọc ngay đầu apply và token chỉ có
# hạn 15 phút. Lab 2026-12-07: EKS mất 13m21s + node group 1m46s + add-on, nên khi tới
# helm_release.argocd token đã hết hạn (Unauthorized) và phải chạy lại aws-up.
# Cần aws-cli v2 trong PATH của máy chạy terraform (WSL ~/tools/bin, CloudShell).
locals {
  eks_exec_args = ["eks", "get-token", "--cluster-name", module.eks.cluster_name, "--region", var.aws_region]
}

# Configure Kubernetes Provider
provider "kubernetes" {
  host                   = module.eks.cluster_endpoint
  cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)

  exec {
    api_version = "client.authentication.k8s.io/v1beta1"
    command     = "aws"
    args        = local.eks_exec_args
  }
}

# Configure Helm Provider
provider "helm" {
  kubernetes {
    host                   = module.eks.cluster_endpoint
    cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)

    exec {
      api_version = "client.authentication.k8s.io/v1beta1"
      command     = "aws"
      args        = local.eks_exec_args
    }
  }
}
