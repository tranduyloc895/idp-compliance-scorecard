#!/usr/bin/env bash
# ============================================================
#  deploy.sh — đổi image Backstage trên EC2 đang chạy (không cần SSH, qua SSM Run Command).
#
#  Lần dựng đầu do `scripts/aws-up.sh --with-backstage` làm (userdata pull image + compose up).
#  Script này chỉ dùng khi CI đã push tag mới và muốn đổi image mà không tạo lại EC2:
#
#    AWS_PROFILE=idp bash backstage/scripts/deploy.sh <tag>
#
#  Image build ở CI (ci-backstage.yml) → ECR retail-store/backstage. EC2 không build.
# ============================================================
set -euo pipefail

TAG="${1:?Usage: $0 <image-tag>}"
REGION="${AWS_REGION:-us-east-1}"
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
IMAGE="${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com/retail-store/backstage:${TAG}"

aws ecr describe-images --region "$REGION" --repository-name retail-store/backstage \
  --image-ids "imageTag=$TAG" >/dev/null || { echo "Không có $IMAGE trong ECR"; exit 1; }

INSTANCE_ID="$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:Name,Values=backstage-portal" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)"
[ "$INSTANCE_ID" != "None" ] || { echo "Không có EC2 backstage-portal đang chạy"; exit 1; }

echo "Deploy $IMAGE → $INSTANCE_ID"
CMD_ID="$(aws ssm send-command --region "$REGION" --instance-ids "$INSTANCE_ID" \
  --document-name AWS-RunShellScript --comment "backstage deploy $TAG" \
  --parameters "commands=[
    \"set -euo pipefail\",
    \"cd /opt/backstage\",
    \"aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin ${IMAGE%%/*}\",
    \"sed -i 's#^BACKSTAGE_IMAGE=.*#BACKSTAGE_IMAGE=$IMAGE#' .env\",
    \"docker compose pull backstage\",
    \"docker compose up -d --no-build\",
    \"docker compose ps\"
  ]" --query Command.CommandId --output text)"

aws ssm wait command-executed --region "$REGION" --command-id "$CMD_ID" --instance-id "$INSTANCE_ID" || true
aws ssm get-command-invocation --region "$REGION" --command-id "$CMD_ID" --instance-id "$INSTANCE_ID" \
  --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
