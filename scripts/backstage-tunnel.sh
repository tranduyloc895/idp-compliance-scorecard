#!/usr/bin/env bash
# Mở SSM port-forwarding tunnel tới Backstage trên EC2 (quyết định D5):
#   http://localhost:7007 -> EC2:7007 (không mở port 7007 ra Internet).
#
#   AWS_PROFILE=idp bash scripts/backstage-tunnel.sh [local-port]
#
# Yêu cầu: aws-cli v2 và session-manager-plugin trong PATH (WSL ~/tools/bin).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

LOCAL_PORT="${1:-7007}"
REMOTE_PORT="${BACKSTAGE_REMOTE_PORT:-7007}"

need aws "Cài aws-cli v2 trong WSL (scripts/wsl-tools.sh)."
need session-manager-plugin "Cài AWS session-manager-plugin vào ~/tools/bin."

INSTANCE_ID="${BACKSTAGE_INSTANCE_ID:-}"
if [ -z "$INSTANCE_ID" ]; then
  INSTANCE_ID="$(aws ec2 describe-instances --region "$AWS_REGION" \
    --filters "Name=tag:Name,Values=backstage-portal" "Name=instance-state-name,Values=running" \
    --query 'Reservations[0].Instances[0].InstanceId' --output text 2>/dev/null || true)"
fi
[ -n "$INSTANCE_ID" ] && [ "$INSTANCE_ID" != "None" ] || \
  die "Không tìm thấy EC2 backstage-portal đang chạy ở $AWS_REGION (đã chạy aws-up.sh --with-backstage?)."

log "Mở SSM tunnel tới $INSTANCE_ID: http://localhost:${LOCAL_PORT} -> remote:${REMOTE_PORT} (Ctrl+C để đóng)"
exec aws ssm start-session \
  --region "$AWS_REGION" \
  --target "$INSTANCE_ID" \
  --document-name AWS-StartPortForwardingSession \
  --parameters "portNumber=[\"${REMOTE_PORT}\"],localPortNumber=[\"${LOCAL_PORT}\"]"

