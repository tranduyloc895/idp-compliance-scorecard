variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Project name used in resource tags"
  type        = string
  default     = "idp-compliance-scorecard"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "Dev"
}

variable "instance_type" {
  description = "EC2 instance type for Backstage host"
  type        = string
  default     = "t3.small"
}

variable "key_name" {
  description = "EC2 Key Pair name for SSH access (leave empty to disable SSH key)"
  type        = string
  default     = ""
}

variable "ami_id" {
  description = "Amazon Linux 2023 AMI ID (region-specific). Leave empty to use data source lookup."
  type        = string
  default     = ""
}

variable "allowed_ssh_cidrs" {
  description = "CIDR blocks allowed for SSH access (port 22)"
  type        = list(string)
  default     = []
}

variable "volume_size_gb" {
  description = "Root EBS volume size in GB"
  type        = number
  default     = 20
}

variable "state_bucket" {
  description = "S3 bucket chứa Terraform state (output của 00-bootstrap)"
  type        = string
}

variable "allowed_http_cidrs" {
  # Quyết định D5: mặc định rỗng (KHÔNG mở port 7007 ra Internet); truy cập Backstage
  # qua SSM port-forwarding tunnel (scripts/backstage-tunnel.sh -> http://localhost:7007).
  description = "CIDR được truy cập Backstage port 7007. Mặc định rỗng = đóng port 7007 (dùng SSM tunnel)."
  type        = list(string)
  default     = []
}

variable "backstage_base_url" {
  # Quyết định D5: truy cập qua SSM tunnel nên URL cố định http://localhost:7007,
  # callback OAuth không đổi khi Elastic IP thay đổi giữa các buổi lab.
  description = "BACKSTAGE_BASE_URL cho frontend/backend và GitHub OAuth callback"
  type        = string
  default     = "http://localhost:7007"
}

variable "backstage_image" {
  # Image build ở CI (_build-push.yml, service backstage), EC2 chỉ pull. aws-up lấy tag mới nhất.
  description = "Image Backstage đầy đủ: <account>.dkr.ecr.<region>.amazonaws.com/retail-store/backstage:<tag>"
  type        = string
  default     = ""
}

variable "ssm_prefix" {
  description = "Tiền tố SSM Parameter Store chứa secret/URL"
  type        = string
  default     = "/idp"
}
