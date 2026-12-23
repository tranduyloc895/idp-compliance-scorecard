output "instance_id" {
  description = "EC2 instance ID of the Backstage host"
  value       = aws_instance.backstage.id
}

output "elastic_ip" {
  description = "Elastic IP address assigned to Backstage EC2 (outbound/reference; UI accessed via SSM tunnel)"
  value       = aws_eip.backstage.public_ip
}

output "public_ip" {
  description = "Public IP of the EC2 instance (same as Elastic IP after association)"
  value       = aws_eip.backstage.public_ip
}

output "backstage_url" {
  description = "URL to access the Backstage UI (via SSM port-forwarding tunnel — D5)"
  value       = var.backstage_base_url
}

output "github_oauth_callback_url" {
  description = "Fixed GitHub OAuth App redirect/callback URL (via SSM tunnel — D5)"
  value       = "${var.backstage_base_url}/api/auth/github/handler/frame"
}

output "ssm_tunnel_command" {
  description = "Command to open local SSM port-forwarding tunnel to Backstage"
  value       = "bash scripts/backstage-tunnel.sh"
}

output "security_group_id" {
  description = "Security group ID attached to the Backstage EC2 instance"
  value       = aws_security_group.backstage.id
}
