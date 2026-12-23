#!/usr/bin/env bash
# Dựng LỚP TẠO-HUỶ cho một buổi lab (tính tiền theo giờ):
#   preflight -> 01-network -> 02-cluster-eks (+ Argo CD + root app) -> secret từ SSM
#   -> chờ Argo apps Synced/Healthy -> ghi URL engine vào SSM -> [05-backstage-ec2] -> smoke.sh
#
#   bash scripts/aws-up.sh [--dry-run] [--yes] [--with-backstage] [--skip-smoke]
#
# --with-backstage: EC2 pull image retail-store/backstage (CI build) — tag mới nhất trong ECR
#   hoặc BACKSTAGE_TAG=<tag>. Port 7007 KHÔNG mở ra Internet (quyết định D5); truy cập
#   qua SSM tunnel (scripts/backstage-tunnel.sh -> http://localhost:7007) và đăng nhập
#   GitHub OAuth (tắt guest trên EC2 — quyết định D4).
#
# Không build image (quyết định #6): image phải có sẵn trong ECR do CI "build-all".
# Luôn kết thúc buổi lab bằng: bash scripts/aws-down.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
parse_common_flags "$@"
WITH_BACKSTAGE=0; SKIP_SMOKE=0
for a in "$@"; do
  case "$a" in
    --with-backstage) WITH_BACKSTAGE=1 ;;
    --skip-smoke) SKIP_SMOKE=1 ;;
  esac
done
APPS_TIMEOUT="${APPS_TIMEOUT:-2400}"   # giây chờ Argo apps

init_aws_context
evidence_init "up"
log "=== aws-up (dry-run=$DRY_RUN, backstage=$WITH_BACKSTAGE) ==="

# ── 0. Preflight ─────────────────────────────────────────────────────────────
preflight() {
  local ok=1
  state_bucket_exists || { warn "Chưa có state bucket $TF_STATE_BUCKET -> chạy scripts/aws-foundation-up.sh"; ok=0; }
  if state_bucket_exists; then
    state_exists 03-ecr || { warn "Chưa có 03-ecr (lớp nền)"; ok=0; }
  fi

  # Image phải có trong ECR với đúng tag mà GitOps tham chiếu.
  local reg; reg="$(awk '/registry:/ {print $2}' "$ROOT/idp-gitops/apps/image-registry.yaml")"
  local expect="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
  if [ "$reg" != "$expect" ]; then
    warn "idp-gitops/apps/image-registry.yaml registry='$reg' (cần '$expect'). Chạy workflow build-all."
    ok=0
  fi
  local svc tag
  for svc in ui cart catalog orders checkout; do
    tag="$(awk '/^  tag:/ {gsub(/"/,"",$2); print $2}' "$ROOT/idp-gitops/apps/$svc/values.yaml")"
    check_image "$svc" "$tag" || ok=0
  done
  tag="$(awk '/newTag:/ {print $2}' "$ROOT/idp-gitops/compliance/compliance-engine/kustomization.yaml")"
  check_image compliance-engine "$tag" || ok=0
  # Workload B (thực nghiệm): image tự build, CI ci-workload-b.yml ghi <registry>/...:<tag>@<digest>.
  local b_img b_ref
  b_img="$(awk '$1 == "image:" {print $2; exit}' "$ROOT/idp-gitops/experiments/workload-b-excellent/deployment.yaml")"
  b_ref="${b_img%@*}"
  if [ "${b_ref%%/*}" != "$expect" ]; then
    warn "workload-b-excellent image='$b_img' chưa trỏ tới ECR '$expect'. Chạy workflow ci-workload-b."
    ok=0
  else
    check_image workload-b-excellent "${b_ref##*:}" || ok=0
  fi

  # Golden Path services dưới idp-gitops/golden/<name>/values.yaml (ECR prefix golden/*)
  local gvf gsvc gtag
  shopt -s nullglob
  for gvf in "$ROOT"/idp-gitops/golden/*/values.yaml; do
    gsvc="$(basename "$(dirname "$gvf")")"
    gtag="$(awk '/^  tag:/ {gsub(/"/,"",$2); print $2; exit}' "$gvf")"
    check_ecr_image "golden/$gsvc" "$gtag" || ok=0
  done
  shopt -u nullglob

  if [ "$WITH_BACKSTAGE" = "1" ]; then
    backstage_preflight || ok=0
  fi

  # Argo CD đồng bộ từ GitHub, không từ máy local.
  local rev="${TF_VAR_gitops_revision:-main}"
  if git -C "$ROOT" rev-parse --verify -q "origin/$rev" >/dev/null; then
    if [ -n "$(git -C "$ROOT" diff "origin/$rev" -- idp-gitops 2>/dev/null)" ]; then
      warn "idp-gitops local khác origin/$rev: Argo CD sẽ dùng bản trên GitHub ($rev)."
    fi
  fi
  [ "$ok" = "1" ]
}

# Backstage EC2: image (tag mới nhất hoặc BACKSTAGE_TAG), kiểm tham số SSM bắt buộc cho
# GitHub OAuth (D4), và đóng port 7007 ra Internet (allowed_http_cidrs=[], SSM tunnel D5).
backstage_preflight() {
  local tag="${BACKSTAGE_TAG:-}"
  if [ -z "$tag" ]; then
    tag="$(aws ecr describe-images --repository-name retail-store/backstage       --query 'sort_by(imageDetails[?imageTags!=`null`], &imagePushedAt)[-1].imageTags[0]' --output text 2>/dev/null || true)"
    [ "$tag" = "None" ] && tag=""
  fi
  if [ -z "$tag" ]; then
    warn "Chưa có image retail-store/backstage trong ECR (CI ci-backstage.yml chạy sau khi merge)."; return 1
  fi
  check_image backstage "$tag" || return 1
  export TF_VAR_backstage_image="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/retail-store/backstage:$tag"
  # t3.small (mặc định của Terraform) chưa thử trên AWS; lab 4–6 dùng t3.medium.
  # Đặt biến môi trường TF_VAR_instance_type để đổi nếu cần.
  export TF_VAR_instance_type="${TF_VAR_instance_type:-t3.medium}"

  # Quyết định D5: không mở port 7007 trên SG; truy cập qua SSM tunnel http://localhost:7007.
  export TF_VAR_allowed_http_cidrs="[]"
  export TF_VAR_backstage_base_url="${BACKSTAGE_BASE_URL:-http://localhost:7007}"

  # Kiểm tồn tại các tham số SSM bắt buộc cho app-config.ec2.yaml (KHÔNG đọc/in giá trị).
  local ssm_ok=1 p
  for p in backstage/github-client-id backstage/github-client-secret backstage/service-token; do
    if ! aws ssm get-parameter --region "$AWS_REGION" --name "$SSM_PREFIX/$p" >/dev/null 2>&1; then
      warn "Thiếu tham số SSM bắt buộc $SSM_PREFIX/$p -> điền scripts/secrets.env và chạy scripts/ssm-put-secrets.sh"
      ssm_ok=0
    fi
  done
  [ "$ssm_ok" = "1" ] || return 1

  if aws ssm get-parameter --region "$AWS_REGION" --name "$SSM_PREFIX/backstage/scaffolder-token" >/dev/null 2>&1; then
    log "SSM $SSM_PREFIX/backstage/scaffolder-token: có"
  else
    log "SSM $SSM_PREFIX/backstage/scaffolder-token: chưa đặt (tuỳ chọn; cần cho Golden Path PR)"
  fi

  log "backstage image=$TF_VAR_backstage_image, instance_type=$TF_VAR_instance_type, port 7007 đóng (SSM tunnel $TF_VAR_backstage_base_url)"
}

ssm_run_ec2() { # ssm_run_ec2 <instance-id> <comment> <command> -> in stdout, return 0 nếu Success
  local iid="$1" comment="$2" cmd="$3" params cmd_id status
  params="$(python3 -c 'import json,sys; print(json.dumps({"commands":[sys.argv[1]]}))' "$cmd")"
  cmd_id="$(aws ssm send-command --region "$AWS_REGION" --instance-ids "$iid" \
    --document-name AWS-RunShellScript --comment "$comment" \
    --parameters "$params" --query Command.CommandId --output text)"
  aws ssm wait command-executed --region "$AWS_REGION" --command-id "$cmd_id" --instance-id "$iid" 2>/dev/null || true
  status="$(aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$cmd_id" --instance-id "$iid" \
    --query Status --output text 2>/dev/null || echo Failed)"
  aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$cmd_id" --instance-id "$iid" \
    --query StandardOutputContent --output text 2>/dev/null || true
  [ "$status" = "Success" ]
}

check_ecr_image() { # check_ecr_image <repo> <tag>
  local repo="$1" tag="$2"
  if [ -z "$tag" ] || [ "$tag" = "not-built" ] || [ "$tag" = "bootstrap" ]; then
    warn "image $repo: tag chưa được CI ghi (${tag:-rỗng})"; return 1
  fi
  if aws ecr describe-images --repository-name "$repo" --image-ids "imageTag=$tag" >/dev/null 2>&1; then
    log "image ok  $repo:$tag"
  else
    warn "image $repo:$tag không có trong ECR"; return 1
  fi
}

check_image() { # check_image <svc> <tag>
  check_ecr_image "retail-store/$1" "$2"
}

if ! preflight; then
  [ "$DRY_RUN" = "1" ] && warn "Preflight FAIL (dry-run vẫn tiếp tục để xem plan)." || die "Preflight FAIL — sửa các mục trên trước khi tạo tài nguyên tốn tiền."
fi
timing preflight

confirm "Tạo VPC + EKS (tính tiền theo giờ) trong $ACCOUNT_ID?"
echo "aws-up started $(date -u +%FT%TZ) account=$ACCOUNT_ID" >> "$EVIDENCE_DIR/steps.log"

# ── 1. Network + EKS + Argo CD ──────────────────────────────────────────────
tf_apply_or_plan 01-network
timing network

if [ "$DRY_RUN" = "1" ] && ! state_has_resources 01-network; then
  warn "Dry-run: 01-network chưa có resource (chưa dựng hoặc đã aws-down) nên không plan được 02-cluster-eks (remote state)."
  log "Dry-run xong. Evidence: $EVIDENCE_DIR"
  exit 0
fi
tf_apply_or_plan 02-cluster-eks
timing eks

if [ "$DRY_RUN" = "1" ]; then
  [ "$WITH_BACKSTAGE" = "1" ] && tf_apply_or_plan 05-backstage-ec2
  log "Dry-run xong. Evidence: $EVIDENCE_DIR"
  exit 0
fi

# ── 2. Secret từ SSM ────────────────────────────────────────────────────────
init_kubectl
bash "$ROOT/scripts/k8s-secrets.sh"
timing secrets

# ── 3. Chờ Argo CD apps ─────────────────────────────────────────────────────
log "Chờ Argo CD Applications Synced/Healthy (tối đa ${APPS_TIMEOUT}s)"
deadline=$(( $(date +%s) + APPS_TIMEOUT ))
while :; do
  table="$(kc -n argocd get applications.argoproj.io \
    -o custom-columns=NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status --no-headers 2>/dev/null || true)"
  total=$(echo "$table" | grep -c . || true)
  bad=$(echo "$table" | awk 'NF && ($2!="Synced" || $3!="Healthy")' | grep -c . || true)
  log "apps: $total, chưa xong: $bad"
  if [ "$total" -gt 1 ] && [ "$bad" -eq 0 ]; then break; fi
  if [ "$(date +%s)" -gt "$deadline" ]; then
    echo "$table" | tee "$EVIDENCE_DIR/argocd-apps-timeout.txt"
    collect_diagnostics
    die "Timeout chờ Argo CD apps. Xem: kubectl -n argocd get applications; cluster VẪN ĐANG CHẠY -> sửa hoặc chạy aws-down.sh"
  fi
  sleep 30
done
echo "$table" > "$EVIDENCE_DIR/argocd-apps.txt"
timing argocd_healthy

# ── 4. URL engine & Argo CD cho Backstage (internal LBs + token account backstage) ──
lb=""
for _ in $(seq 1 30); do
  lb="$(kc -n compliance get svc compliance-engine-internal -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null || true)"
  [ -n "$lb" ] && break; sleep 10
done
if [ -n "$lb" ]; then
  aws ssm put-parameter --name "$SSM_PREFIX/backstage/compliance-engine-url" --type String \
    --value "http://$lb:8000" --overwrite >/dev/null
  log "SSM $SSM_PREFIX/backstage/compliance-engine-url = http://$lb:8000"
else
  warn "Internal LB chưa có hostname (Backstage EC2 chưa gọi được engine)."
fi

argo_lb=""
for _ in $(seq 1 30); do
  argo_lb="$(kc -n argocd get svc argocd-server-internal -o jsonpath='{.status.loadBalancer.ingress[0].hostname}' 2>/dev/null || true)"
  [ -n "$argo_lb" ] && break; sleep 10
done
if [ -n "$argo_lb" ]; then
  aws ssm put-parameter --name "$SSM_PREFIX/backstage/argocd-url" --type String \
    --value "http://$argo_lb" --overwrite >/dev/null
  log "SSM $SSM_PREFIX/backstage/argocd-url = http://$argo_lb"
else
  warn "Internal LB argocd-server-internal chưa có hostname (Backstage EC2 chưa gọi được Argo CD)."
fi

# Sinh token cho account `backstage` (read-only applications, get) qua Argo CD REST API
# (port-forward ngắn hạn tới svc/argocd-server, không in mật khẩu hay token ra log).
generate_argocd_backstage_token() {
  [ "$KC_MODE" = "native" ] || die "Sinh token Argo CD cần kubectl native để port-forward tới svc/argocd-server."
  local pw pf_pid pf_port="${ARGOCD_PF_PORT:-18088}" argo_token=""
  pw="$(kc -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' 2>/dev/null | base64 -d 2>/dev/null || true)"
  [ -n "$pw" ] || die "Không đọc được argocd-initial-admin-secret để sinh token cho account backstage."

  kubectl -n argocd port-forward svc/argocd-server "${pf_port}:80" >/dev/null 2>&1 &
  pf_pid=$!
  for _ in $(seq 1 20); do
    if curl -fsS --max-time 2 "http://127.0.0.1:${pf_port}/healthz" >/dev/null 2>&1; then break; fi
    sleep 1
  done

  argo_token="$(ARGOCD_ADMIN_PW="$pw" ARGOCD_PF_PORT="$pf_port" python3 - <<'PY' || true
import json, os, urllib.request

base = f"http://127.0.0.1:{os.environ['ARGOCD_PF_PORT']}"
pw = os.environ["ARGOCD_ADMIN_PW"]

req = urllib.request.Request(
    f"{base}/api/v1/session",
    data=json.dumps({"username": "admin", "password": pw}).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=15) as r:
    session_token = json.loads(r.read().decode("utf-8"))["token"]

req2 = urllib.request.Request(
    f"{base}/api/v1/account/backstage/token",
    data=json.dumps({"expiresIn": 86400}).encode("utf-8"),
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {session_token}",
    },
    method="POST",
)
with urllib.request.urlopen(req2, timeout=15) as r:
    print(json.loads(r.read().decode("utf-8"))["token"], end="")
PY
)"
  kill "$pf_pid" >/dev/null 2>&1 || true
  wait "$pf_pid" >/dev/null 2>&1 || true
  unset pw

  [ -n "$argo_token" ] || die "Không sinh được API token cho account Argo CD 'backstage' (kiểm accounts.backstage trong argocd-cm)."
  aws ssm put-parameter --name "$SSM_PREFIX/backstage/argocd-token" --type SecureString \
    --value "$argo_token" --overwrite >/dev/null
  unset argo_token
  log "SSM $SSM_PREFIX/backstage/argocd-token (SecureString, account backstage, hạn 24h) — đã ghi"
}

# ── 5. Backstage EC2 (tuỳ chọn) ─────────────────────────────────────────────
if [ "$WITH_BACKSTAGE" = "1" ]; then
  [ -n "$lb" ] || die "Backstage EC2 cần URL engine trong SSM (internal LB chưa có hostname)."
  [ -n "$argo_lb" ] || die "Backstage EC2 cần URL Argo CD trong SSM (argocd-server-internal chưa có hostname)."
  generate_argocd_backstage_token
  tf_apply_or_plan 05-backstage-ec2
  timing backstage_ec2
  bs_instance_id="$(tf_output 05-backstage-ec2 instance_id)"
  bs_url="$(tf_output 05-backstage-ec2 backstage_url)"
  printf '%s (SSM tunnel: bash scripts/backstage-tunnel.sh)\n' "$bs_url" > "$EVIDENCE_DIR/backstage-url.txt"
  log "Chờ Backstage trên $bs_instance_id qua SSM Run Command (userdata: Docker, pull image, compose up; tối đa 15 phút)"
  for i in $(seq 1 60); do
    ping_status="$(aws ssm describe-instance-information --region "$AWS_REGION" \
      --filters "Key=InstanceIds,Values=$bs_instance_id" \
      --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null || true)"
    if [ "$ping_status" = "Online" ]; then
      if readiness_out="$(ssm_run_ec2 "$bs_instance_id" "backstage-readiness" \
        'curl -fsS --max-time 5 http://localhost:7007/.backstage/health/v1/readiness' 2>/dev/null)"; then
        printf '%s\n' "$readiness_out" > "$EVIDENCE_DIR/backstage-readiness.json"
        break
      fi
    fi
    [ "$i" -eq 60 ] && die "Backstage chưa ready sau 15 phút (SSM ping=$ping_status). Xem /var/log/userdata.log qua SSM Session Manager; EC2/EKS VẪN ĐANG CHẠY."
    sleep 15
  done
  timing backstage_ready

  # Kiểm guest bị từ chối trên EC2 (quyết định D4)
  guest_code="$(ssm_run_ec2 "$bs_instance_id" "backstage-guest-disabled" \
    'curl -sS -o /dev/null -w "%{http_code}" -H "X-Requested-With: XMLHttpRequest" http://localhost:7007/api/auth/guest/refresh' \
    2>/dev/null | tr -d '[:space:]' || true)"
  if [ "$guest_code" = "200" ]; then
    warn "Backstage guest auth vẫn trả HTTP 200 trên EC2 — kiểm BACKSTAGE_AUTH_CONFIG trong /opt/backstage/.env"
  else
    log "Backstage guest auth bị từ chối trên EC2 (HTTP ${guest_code:-unknown}) — OK"
  fi

  # Kiểm proxy → engine qua internal LB bằng token tĩnh backend.auth.externalAccess (không in token).
  # aws-up kiểm proxy TRƯỚC smoke.sh nên có thể chưa có scan toàn cluster: 404
  # "No cluster-wide scores" vẫn chứng minh đường EC2 → internal LB → engine.
  proxy_raw="$(ssm_run_ec2 "$bs_instance_id" "backstage-proxy-check" \
    'set -euo pipefail; set -a; source /opt/backstage/.env; set +a; body="$(mktemp)"; trap "rm -f $body" EXIT; code="$(curl -sS -o "$body" -w "%{http_code}" -H "Authorization: Bearer ${BACKSTAGE_SERVICE_TOKEN}" http://localhost:7007/api/proxy/compliance-engine/scores || true)"; printf "HTTP_CODE=%s\n" "$code"; cat "$body"' \
    2>/dev/null || true)"
  code="$(printf '%s\n' "$proxy_raw" | sed -n 's/^HTTP_CODE=//p' | head -1)"
  printf '%s\n' "$proxy_raw" | sed '/^HTTP_CODE=/d' > "$EVIDENCE_DIR/backstage-proxy-scores.json"
  if [ "$code" = "200" ]; then
    log "Backstage proxy → engine OK (static service token; mở UI qua scripts/backstage-tunnel.sh)"
  elif [ "$code" = "404" ] && grep -q 'No cluster-wide scores' "$EVIDENCE_DIR/backstage-proxy-scores.json"; then
    log "Backstage proxy → engine OK (static service token; engine trả 404: chưa có scan toàn cluster)"
  else
    warn "Backstage proxy → engine lỗi (HTTP ${code:-unknown}): kiểm SG internal LB / COMPLIANCE_ENGINE_URL / BACKSTAGE_SERVICE_TOKEN trong /opt/backstage/.env"
  fi
fi

# ── 6. Smoke ────────────────────────────────────────────────────────────────
if [ "$SKIP_SMOKE" = "0" ]; then
  EVIDENCE_DIR="$EVIDENCE_DIR" bash "$ROOT/scripts/smoke.sh"
  timing smoke
fi

argo_pw="$(kc -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' 2>/dev/null | base64 -d 2>/dev/null || true)"
cat <<EOF

=== aws-up xong ($(( $(date +%s) - T_START ))s) — cluster đang tính tiền ===
Port-forward (chạy nơi có kubectl, ví dụ CloudShell):
  kubectl -n argocd port-forward svc/argocd-server 8080:80        # http://localhost:8080  user admin / ${argo_pw:+<argocd-initial-admin-secret>}
  kubectl -n compliance port-forward svc/compliance-engine 8000:8000  # http://localhost:8000/docs
  kubectl -n retail-store port-forward svc/ui 8081:80             # Retail Store UI
  kubectl -n monitoring port-forward svc/kps-grafana 3000:80      # Grafana (admin / SSM $SSM_PREFIX/monitoring/grafana-admin-password)
${bs_url:+Backstage (SSM tunnel, GitHub OAuth): bash scripts/backstage-tunnel.sh  # mở $bs_url/compliance
}Argo CD admin password: kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
Evidence: $EVIDENCE_DIR
Kết thúc buổi lab: bash scripts/aws-down.sh
EOF
