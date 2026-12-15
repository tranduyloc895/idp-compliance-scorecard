#!/usr/bin/env bash
# Dựng LỚP TẠO-HUỶ cho một buổi lab (tính tiền theo giờ):
#   preflight -> 01-network -> 02-cluster-eks (+ Argo CD + root app) -> secret từ SSM
#   -> chờ Argo apps Synced/Healthy -> ghi URL engine vào SSM -> [05-backstage-ec2] -> smoke.sh
#
#   bash scripts/aws-up.sh [--dry-run] [--yes] [--with-backstage] [--skip-smoke]
#
# --with-backstage: EC2 pull image retail-store/backstage (CI build) — tag mới nhất trong ECR
#   hoặc BACKSTAGE_TAG=<tag>. Port 7007 chỉ mở cho IP public của máy chạy script
#   (checkip.amazonaws.com) hoặc BACKSTAGE_ALLOWED_CIDR=<cidr>: đăng nhập là guest (chỉ cho lab).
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

# Backstage EC2: image (tag mới nhất hoặc BACKSTAGE_TAG) + CIDR được vào port 7007.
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
  # t3.small (mặc định của Terraform) chưa thử trên AWS; lab 4 và 5 dùng t3.medium.
  # Đặt biến môi trường TF_VAR_instance_type để đổi nếu cần.
  export TF_VAR_instance_type="${TF_VAR_instance_type:-t3.medium}"

  local cidr="${BACKSTAGE_ALLOWED_CIDR:-}"
  if [ -z "$cidr" ]; then
    local ip; ip="$(curl -fsS --max-time 10 https://checkip.amazonaws.com 2>/dev/null | tr -d '[:space:]' || true)"
    [[ "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] && cidr="$ip/32"
  fi
  if [ -z "$cidr" ]; then
    warn "Không xác định được IP public: đặt BACKSTAGE_ALLOWED_CIDR=<ip>/32"; return 1
  fi
  export TF_VAR_allowed_http_cidrs="[\"$cidr\"]"
  log "backstage image=$TF_VAR_backstage_image, instance_type=$TF_VAR_instance_type, port 7007 chỉ mở cho $cidr"
}

check_image() { # check_image <svc> <tag>
  if [ -z "$2" ] || [ "$2" = "not-built" ]; then
    warn "image $1: tag chưa được CI ghi (not-built)"; return 1
  fi
  if aws ecr describe-images --repository-name "retail-store/$1" --image-ids "imageTag=$2" >/dev/null 2>&1; then
    log "image ok  retail-store/$1:$2"
  else
    warn "image retail-store/$1:$2 không có trong ECR"; return 1
  fi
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

# ── 4. URL engine cho Backstage (internal LB) ───────────────────────────────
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

# ── 5. Backstage EC2 (tuỳ chọn) ─────────────────────────────────────────────
if [ "$WITH_BACKSTAGE" = "1" ]; then
  [ -n "$lb" ] || die "Backstage EC2 cần URL engine trong SSM (internal LB chưa có hostname)."
  tf_apply_or_plan 05-backstage-ec2
  timing backstage_ec2
  bs_url="$(tf_output 05-backstage-ec2 backstage_url)"
  echo "$bs_url" > "$EVIDENCE_DIR/backstage-url.txt"
  log "Chờ Backstage $bs_url (userdata: Docker, pull image, compose up; tối đa 15 phút)"
  for i in $(seq 1 90); do
    if curl -fsS --max-time 5 "$bs_url/.backstage/health/v1/readiness" > "$EVIDENCE_DIR/backstage-readiness.json" 2>/dev/null; then
      break
    fi
    [ "$i" -eq 90 ] && die "Backstage chưa ready sau 15 phút. Xem /var/log/userdata.log qua SSM Session Manager; EC2/EKS VẪN ĐANG CHẠY."
    sleep 10
  done
  timing backstage_ready
  # Proxy → engine qua internal LB, bằng token guest (proxy backend yêu cầu xác thực).
  token="$(curl -fsS "$bs_url/api/auth/guest/refresh" -H 'X-Requested-With: XMLHttpRequest'     | python3 -c 'import json,sys; print(json.load(sys.stdin)["backstageIdentity"]["token"])')"
  # aws-up kiểm proxy TRƯỚC smoke.sh nên có thể chưa có scan nào: engine trả 404
  # "No cluster-wide scores" vẫn chứng minh đường EC2 → internal LB → engine (lab 2026-12-07
  # báo lỗi nhầm vì dùng curl -f). smoke.sh chỉ scan namespace: điểm cluster trên
  # /compliance cần một scan toàn cluster (nút Run Scan hoặc POST /scans {}).
  code="$(curl -sS -o "$EVIDENCE_DIR/backstage-proxy-scores.json" -w '%{http_code}'     -H "Authorization: Bearer $token" "$bs_url/api/proxy/compliance-engine/scores" || true)"
  if [ "$code" = "200" ]; then
    log "Backstage proxy → engine OK ($bs_url/compliance)"
  elif [ "$code" = "404" ] && grep -q 'No cluster-wide scores' "$EVIDENCE_DIR/backstage-proxy-scores.json"; then
    log "Backstage proxy → engine OK (engine trả 404: chưa có scan toàn cluster)"
  else
    warn "Backstage proxy → engine lỗi (HTTP $code): kiểm SG internal LB / COMPLIANCE_ENGINE_URL trong /opt/backstage/.env"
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
${bs_url:+Backstage: $bs_url/compliance  (guest, chỉ IP được phép)
}Argo CD admin password: kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
Evidence: $EVIDENCE_DIR
Kết thúc buổi lab: bash scripts/aws-down.sh
EOF
