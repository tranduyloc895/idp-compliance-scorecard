#!/usr/bin/env bash
# E2E dashboard Backstage KHÔNG cần cluster (GitHub Actions). Không chạy trên máy dev
# Windows (quy ước dự án: không docker compose local).
#
#   1. scripts/engine-smoke.sh với KEEP_UP=1: engine fixture mode + Postgres + Redis,
#      có scan cluster và scan namespace compliance-test (3 workload A/B/C).
#   2. docker compose (backstage/) với image đã build: Backstage + Postgres,
#      COMPLIANCE_ENGINE_URL=http://host.docker.internal:8000.
#   3. API: proxy không token → 401; có token guest → 200 cho scores/workloads/
#      infrastructure/findings?workload=/recommendation; kiểm điểm A/B/C và domain
#      không ok có score null (audit 5.2); catalog System + 5 Component + Template;
#      scaffolder /v2/dry-run kiểm cây PR 3 đường dẫn + build/chạy Go skeleton /health (PR 4).
#   4. Playwright (packages/app/e2e-tests): ảnh chụp, console, request proxy (không có Argo CD).
#   4b. Argo CD giả (scripts/fake-argocd-server.py) + app-config.argocd.yaml: kiểm API backend
#       Argo CD và Playwright xác nhận Overview + CI/CD hiện Synced/Healthy (PR 3).
#   5. Lớp EC2 (app-config.ec2.yaml, giá trị giả, không có Argo CD): readiness 200,
#      /api/auth/guest/refresh bị từ chối, /api/auth/github/start?env=production chuyển hướng 302
#      tới GitHub, proxy chấp nhận static token backend.auth.externalAccess (PR 2, audit #25).
#
#   BACKSTAGE_IMAGE=backstage:ci EVIDENCE_DIR=... bash scripts/backstage-e2e.sh
#   Cần: docker, curl, python3; yarn install + playwright chromium trong backstage/.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BS_DIR="$ROOT/backstage"
ENGINE_DIR="$ROOT/compliance-engine"
EVIDENCE_DIR="${EVIDENCE_DIR:-$ROOT/backstage-e2e-evidence}"
BS="${BS_URL:-http://localhost:7007}"
NS_TEST="compliance-test"
export BACKSTAGE_IMAGE="${BACKSTAGE_IMAGE:?set BACKSTAGE_IMAGE (image already built)}"
export BACKSTAGE_BASE_URL="$BS"
export BACKSTAGE_AUTH_CONFIG="app-config.guest.yaml"
export COMPLIANCE_ENGINE_URL="http://host.docker.internal:8000"
export GITHUB_SCAFFOLDER_TOKEN="${GITHUB_SCAFFOLDER_TOKEN:-ci-dummy-dryrun-token}"
export POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-$(head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n')}"
mkdir -p "$EVIDENCE_DIR"

log() { printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$EVIDENCE_DIR/steps.log"; }
t0=$(date +%s)
step_time() { echo "$1=$(( $(date +%s) - t0 ))s" >> "$EVIDENCE_DIR/timings.txt"; }

FAKE_ARGOCD_PID=""
cleanup() {
  docker rm -f golden-skeleton-ci >/dev/null 2>&1 || true
  if [ -n "$FAKE_ARGOCD_PID" ]; then
    kill "$FAKE_ARGOCD_PID" >/dev/null 2>&1 || true
    wait "$FAKE_ARGOCD_PID" >/dev/null 2>&1 || true
  fi
  (cd "$BS_DIR" && docker compose logs --no-color > "$EVIDENCE_DIR/backstage-compose.log" 2>&1 || true)
  (cd "$ENGINE_DIR" && docker compose logs --no-color > "$EVIDENCE_DIR/engine-compose.log" 2>&1 || true)
  if [ "${KEEP_UP:-0}" != "1" ]; then
    (cd "$BS_DIR" && docker compose down -v >/dev/null 2>&1 || true)
    (cd "$ENGINE_DIR" && docker compose down -v >/dev/null 2>&1 || true)
  fi
}
trap cleanup EXIT

log "1. engine (fixtures) + scans via engine-smoke.sh (KEEP_UP=1)"
KEEP_UP=1 EVIDENCE_DIR="$EVIDENCE_DIR/engine" bash "$ROOT/scripts/engine-smoke.sh"
step_time engine_ready

log "2. backstage compose up (image $BACKSTAGE_IMAGE, no build)"
(cd "$BS_DIR" && docker compose down -v >/dev/null 2>&1 || true)
(cd "$BS_DIR" && docker compose up -d --no-build)
for i in $(seq 1 90); do
  if curl -fsS "$BS/.backstage/health/v1/readiness" > "$EVIDENCE_DIR/readiness.json" 2>/dev/null; then break; fi
  [ "$i" -eq 90 ] && { log "Backstage not ready after 270s"; exit 1; }
  sleep 3
done
step_time backstage_ready
docker image inspect "$BACKSTAGE_IMAGE" --format '{{.Id}} {{.Size}}' > "$EVIDENCE_DIR/image.txt"

log "3a. proxy without token must be 401 (proxy-backend requires user credentials)"
code=$(curl -s -o /dev/null -w '%{http_code}' "$BS/api/proxy/compliance-engine/scores")
echo "no-token /scores -> $code" | tee "$EVIDENCE_DIR/proxy-auth.txt"
[ "$code" = "401" ] || { log "expected 401 without token, got $code"; exit 1; }

log "3a2. CSP must not upgrade requests to https (EC2 serves plain HTTP on an IP)"
csp=$(curl -s -D - -o /dev/null "$BS/" | tr -d '\r' | grep -i '^content-security-policy:' || true)
echo "$csp" > "$EVIDENCE_DIR/csp.txt"
case "$csp" in
  "") log "no Content-Security-Policy header"; exit 1 ;;
  *upgrade-insecure-requests*) log "CSP still has upgrade-insecure-requests"; exit 1 ;;
esac

log "3b. guest token"
curl -fsS "$BS/api/auth/guest/refresh" -H 'X-Requested-With: XMLHttpRequest' > "$EVIDENCE_DIR/.guest.json"
TOKEN=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["backstageIdentity"]["token"])' "$EVIDENCE_DIR/.guest.json")
rm -f "$EVIDENCE_DIR/.guest.json"   # không lưu token vào evidence
api() { curl -fsS -H "Authorization: Bearer $TOKEN" "$BS$1"; }

log "3c. proxy with token → engine"
P=/api/proxy/compliance-engine
api "$P/scores" > "$EVIDENCE_DIR/proxy-scores.json"
api "$P/scores/workloads?namespace=$NS_TEST" > "$EVIDENCE_DIR/proxy-workloads.json"
api "$P/scores/infrastructure" > "$EVIDENCE_DIR/proxy-infrastructure.json"
api "$P/findings?namespace=$NS_TEST&workload=workload-a-poor&status=fail&limit=50" > "$EVIDENCE_DIR/proxy-findings-a-fail.json"
fid=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["data"]["findings"][0]["id"])' "$EVIDENCE_DIR/proxy-findings-a-fail.json")
api "$P/findings/$fid/recommendation" > "$EVIDENCE_DIR/proxy-recommendation.json"
log "recommendation for finding DB id $fid OK"

log "3d. catalog via API"
# Readiness không chờ catalog xử lý xong các location file: đợi tới khi đủ entity (tối đa 120s).
count() { api "/api/catalog/entities/by-query?filter=kind=$1&limit=50" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["items"]))'; }
for i in $(seq 1 40); do
  nc=$(count component || echo 0); nt=$(count template || echo 0); ng=$(count group || echo 0); nu=$(count user || echo 0)
  if [ "$nc" -ge 5 ] && [ "$nt" -ge 1 ] && [ "$ng" -ge 1 ] && [ "$nu" -ge 1 ]; then break; fi
  [ "$i" -eq 40 ] && log "catalog still incomplete after 120s (component=$nc template=$nt group=$ng user=$nu)"
  sleep 3
done
step_time catalog_ingested
api "/api/catalog/entities/by-query?filter=kind=component&limit=50" > "$EVIDENCE_DIR/catalog-components.json"
api "/api/catalog/entities/by-query?filter=kind=system&limit=10" > "$EVIDENCE_DIR/catalog-systems.json"
api "/api/catalog/entities/by-query?filter=kind=template&limit=10" > "$EVIDENCE_DIR/catalog-templates.json"
api "/api/catalog/entities/by-query?filter=kind=group&limit=10" > "$EVIDENCE_DIR/catalog-groups.json"
api "/api/catalog/entities/by-query?filter=kind=user&limit=10" > "$EVIDENCE_DIR/catalog-users.json"

python3 - "$EVIDENCE_DIR" <<'PY'
import json, sys, pathlib
d = pathlib.Path(sys.argv[1])
load = lambda n: json.loads((d / n).read_text())
fail = []
lines = []

def check(cond, msg):
    lines.append(("PASS " if cond else "FAIL ") + msg)
    print(lines[-1])
    if not cond:
        fail.append(msg)

def domains_ok(s, label):
    for dom in s["domains"]:
        if dom["status"] != "ok":
            check(dom["score"] is None, f"{label} {dom['domain']} status={dom['status']} → score null (not 100)")

s = load("proxy-scores.json")
check(s["scope"] == "cluster" and s["valid"] is True, f"cluster score valid (overall {s['overall_score']})")
w = load("proxy-workloads.json")
names = {x["workload_name"]: x for x in w["workloads"]}
check(len(names) == 3, f"3 workloads: {sorted(names)}")
for n, x in names.items():
    check(x["scope"] == "workload", f"{n} scope=workload score={x['overall_score']} class={x['classification']}")
    domains_ok(x, n)
sc = {n: (x["overall_score"] or 0) for n, x in names.items()}
check(sc.get("workload-a-poor", 1e9) < sc.get("workload-c-fair", -1) < sc.get("workload-b-excellent", -1),
      f"ranking A < C < B: {sc}")
i = load("proxy-infrastructure.json")
check(i["scope"] == "infrastructure", f"infrastructure score {i['overall_score']}")
domains_ok(i, "infrastructure")
f = load("proxy-findings-a-fail.json")["data"]["findings"]
check(len(f) > 0 and all(x.get("workload_name") == "workload-a-poor" for x in f),
      f"findings filtered by workload-a-poor: {len(f)}")
r = load("proxy-recommendation.json")
check(bool(r.get("rule_id")), f"rule recommendation {r.get('rule_id')}")

items = lambda n: load(n)["items"]
comps = items("catalog-components.json")
check(len(comps) == 5, f"5 components: {sorted(c['metadata']['name'] for c in comps)}")
bad = [c["metadata"]["name"] for c in comps
       if not c["metadata"].get("annotations", {}).get("argocd/app-name", "").startswith("retail-store-")]
check(not bad, f"argocd/app-name = retail-store-* (bad: {bad})")
expected_workloads = {
    "ui": "retail-store/ui",
    "cart": "retail-store/cart",
    "catalog-svc": "retail-store/catalog",
    "checkout": "retail-store/checkout",
    "orders": "retail-store/orders",
}
bad_wl = [
    (c["metadata"]["name"], c["metadata"].get("annotations", {}).get("idp.compliance/workload"))
    for c in comps
    if c["metadata"].get("annotations", {}).get("idp.compliance/workload") != expected_workloads.get(c["metadata"]["name"])
]
check(not bad_wl, f"idp.compliance/workload annotations match deployments (bad: {bad_wl})")
bad_slug = [
    c["metadata"]["name"]
    for c in comps
    if c["metadata"].get("annotations", {}).get("github.com/project-slug") != "tranduyloc895/idp-compliance-scorecard"
]
check(not bad_slug, f"github.com/project-slug = tranduyloc895/idp-compliance-scorecard (bad: {bad_slug})")
systems = items("catalog-systems.json")
stale_links = []
for ent in comps + systems:
    for lk in ent["metadata"].get("links", []):
        url = lk.get("url", "")
        if "github.com/tranduyloc895/idp-microservices" in url or "github.com/tranduyloc895/idp-gitops" in url:
            stale_links.append((ent["metadata"]["name"], url))
check(not stale_links, f"no stale repo links in catalog (bad: {stale_links})")
check(len(systems) == 1, "1 system")
check(any(t["metadata"]["name"] == "new-microservice" for t in items("catalog-templates.json")), "template new-microservice")
check(any(g["metadata"]["name"] == "platform-team" for g in items("catalog-groups.json")), "group platform-team")
users = items("catalog-users.json")
check(
    any(u["metadata"]["name"] == "tranduyloc895" and "platform-team" in (u.get("spec", {}).get("memberOf") or []) for u in users),
    "user tranduyloc895 in platform-team",
)
(d / "api-checks.txt").write_text("\n".join(lines) + (f"\nFAIL ({len(fail)})\n" if fail else "\nALL PASS\n"))
sys.exit(1 if fail else 0)
PY
step_time api_checks

log "3e. scaffolder /api/scaffolder/v2/dry-run (PR path allow-list) + Go skeleton docker build & /health"
python3 -c 'import yaml' 2>/dev/null || pip install --quiet pyyaml
SKELETON_OUT="$(mktemp -d)"
python3 - "$ROOT/backstage/templates/new-microservice" "$BS" "$TOKEN" "$EVIDENCE_DIR" "$SKELETON_OUT" <<'PY'
import base64, json, pathlib, sys, urllib.request, yaml

tpl_dir = pathlib.Path(sys.argv[1])
bs_url = sys.argv[2]
token = sys.argv[3]
ev_dir = pathlib.Path(sys.argv[4])
out_dir = pathlib.Path(sys.argv[5])

service_name = "ci-dryrun"
template = yaml.safe_load((tpl_dir / "template.yaml").read_text(encoding="utf-8"))

dir_contents = []
for f in sorted((tpl_dir / "skeleton").rglob("*")):
    if f.is_file():
        rel = f.relative_to(tpl_dir).as_posix()
        dir_contents.append({
            "path": rel,
            "base64Content": base64.b64encode(f.read_bytes()).decode("ascii"),
        })

payload = {
    "template": template,
    "values": {
        "serviceName": service_name,
        "description": "CI dry-run verification service",
        "owner": "group:default/platform-team",
    },
    "directoryContents": dir_contents,
}

req = urllib.request.Request(
    f"{bs_url}/api/scaffolder/v2/dry-run",
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    },
    method="POST",
)
with urllib.request.urlopen(req, timeout=60) as resp:
    assert resp.status == 200, f"unexpected HTTP {resp.status}"
    data = json.loads(resp.read().decode("utf-8"))

logs = [((e.get("body") or {}).get("message") or "") for e in data.get("log", [])]
assert any("Dry run complete" in m for m in logs), f"publish:github:pull-request dry-run did not complete: {logs[-10:]}"

files = {f["path"]: base64.b64decode(f["base64Content"]) for f in data.get("directoryContents", [])}
assert files, "scaffolder dry-run produced 0 files"

# Mọi file sinh ra phải nằm trong pr-payload/ và chỉ thuộc 3 đường dẫn hợp lệ (D1).
pr_paths = []
bad_paths = []
for p in sorted(files):
    if not p.startswith("pr-payload/"):
        bad_paths.append(p)
        continue
    rel = p[len("pr-payload/"):]
    pr_paths.append(rel)
    allowed = (
        rel.startswith(f"idp-microservices/golden/{service_name}/")
        or rel == f"idp-gitops/golden/{service_name}/values.yaml"
        or rel == f"idp-gitops/argocd/golden-{service_name}-application.yml"
    )
    if not allowed or ".github/workflows" in rel:
        bad_paths.append(p)

assert not bad_paths, f"forbidden files generated by scaffolder: {bad_paths}"

expected = {
    f"idp-microservices/golden/{service_name}/go.mod",
    f"idp-microservices/golden/{service_name}/main.go",
    f"idp-microservices/golden/{service_name}/main_test.go",
    f"idp-microservices/golden/{service_name}/Dockerfile",
    f"idp-microservices/golden/{service_name}/README.md",
    f"idp-microservices/golden/{service_name}/catalog-info.yaml",
    f"idp-gitops/golden/{service_name}/values.yaml",
    f"idp-gitops/argocd/golden-{service_name}-application.yml",
}
assert set(pr_paths) == expected, f"generated files mismatch:\ngot:      {sorted(pr_paths)}\nexpected: {sorted(expected)}"

# Kiểm YAML và nội dung các file quan trọng (không bị Nunjucks làm hỏng $values)
app_doc = yaml.safe_load(files[f"pr-payload/idp-gitops/argocd/golden-{service_name}-application.yml"].decode("utf-8"))
assert app_doc["metadata"]["name"] == f"golden-{service_name}"
assert app_doc["spec"]["destination"]["namespace"] == "golden-path"
vfiles = app_doc["spec"]["sources"][0]["helm"]["valueFiles"]
assert vfiles == [
    "$values/idp-gitops/apps/image-registry.yaml",
    f"$values/idp-gitops/golden/{service_name}/values.yaml",
], f"unexpected valueFiles: {vfiles}"

val_doc = yaml.safe_load(files[f"pr-payload/idp-gitops/golden/{service_name}/values.yaml"].decode("utf-8"))
assert val_doc["name"] == service_name
assert val_doc["namespace"] == "golden-path"
assert val_doc["image"]["repository"] == f"golden/{service_name}"
assert val_doc["securityContext"]["readOnlyRootFilesystem"] is True

cat_doc = yaml.safe_load(files[f"pr-payload/idp-microservices/golden/{service_name}/catalog-info.yaml"].decode("utf-8"))
ann = cat_doc["metadata"]["annotations"]
assert ann["argocd/app-name"] == f"golden-{service_name}"
assert ann["idp.compliance/workload"] == f"golden-path/{service_name}"
assert ann["github.com/project-slug"] == "tranduyloc895/idp-compliance-scorecard"

# Xuất source Go đã render ra thư mục tạm để build Docker image & test /health
prefix = f"pr-payload/idp-microservices/golden/{service_name}/"
for p, raw in files.items():
    if p.startswith(prefix):
        dest = out_dir / p[len(prefix):]
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)

summary = [
    f"PASS scaffolder /api/scaffolder/v2/dry-run (serviceName={service_name})",
    f"PASS publish:github:pull-request dry-run complete (sourcePath=./pr-payload)",
    f"PASS generated {len(pr_paths)} files strictly within 3 allowed paths:",
] + [f"  - {p}" for p in sorted(pr_paths)]
(ev_dir / "scaffolder-dryrun.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
print("\n".join(summary))
PY

docker build -t golden-skeleton:ci "$SKELETON_OUT"
rm -rf "$SKELETON_OUT"
docker rm -f golden-skeleton-ci >/dev/null 2>&1 || true
docker run -d --name golden-skeleton-ci \
  --read-only --tmpfs /tmp \
  --cap-drop=ALL --security-opt=no-new-privileges \
  --user 65532:65532 \
  -p 127.0.0.1:18089:8080 \
  golden-skeleton:ci >/dev/null
for i in $(seq 1 15); do
  if curl -fsS http://127.0.0.1:18089/health > "$EVIDENCE_DIR/golden-skeleton-health.json" 2>/dev/null; then break; fi
  [ "$i" -eq 15 ] && { docker logs golden-skeleton-ci || true; log "golden-skeleton:ci /health not ready"; exit 1; }
  sleep 1
done
curl -fsS http://127.0.0.1:18089/ > "$EVIDENCE_DIR/golden-skeleton-root.json"
curl -fsS http://127.0.0.1:18089/metrics > "$EVIDENCE_DIR/golden-skeleton-metrics.txt"
python3 - "$EVIDENCE_DIR" <<'PY'
import json, pathlib, sys
ev = pathlib.Path(sys.argv[1])
health = json.loads((ev / "golden-skeleton-health.json").read_text())
root = json.loads((ev / "golden-skeleton-root.json").read_text())
metrics = (ev / "golden-skeleton-metrics.txt").read_text()
assert health == {"service": "ci-dryrun", "status": "ok"}, f"unexpected /health: {health}"
assert root == {"service": "ci-dryrun", "status": "ok"}, f"unexpected /: {root}"
assert 'golden_up{service="ci-dryrun"} 1' in metrics, f"missing golden_up metric:\n{metrics}"
print("PASS golden-skeleton:ci hardened container (/health, /, /metrics) OK")
PY
docker rm -f golden-skeleton-ci >/dev/null 2>&1 || true
step_time scaffolder_dryrun

log "4. Playwright (screenshots, console, proxy requests; backend running WITHOUT Argo CD config)"
(cd "$BS_DIR" && CI=1 PLAYWRIGHT_URL="$BS" E2E_EVIDENCE_DIR="$EVIDENCE_DIR/screens" yarn test:e2e)
step_time playwright

log "4b. Argo CD plugin E2E (fake Argo CD server returning Synced/Healthy fixture)"
(cd "$BS_DIR" && docker compose logs --no-color > "$EVIDENCE_DIR/backstage-compose-guest.log" 2>&1 || true)
FAKE_ARGOCD_TOKEN="ci-dummy-argocd-token"
FAKE_ARGOCD_PORT="18080"
FAKE_ARGOCD_HOST="0.0.0.0" FAKE_ARGOCD_PORT="$FAKE_ARGOCD_PORT" FAKE_ARGOCD_TOKEN="$FAKE_ARGOCD_TOKEN" \
  python3 "$ROOT/scripts/fake-argocd-server.py" > "$EVIDENCE_DIR/fake-argocd.log" 2>&1 &
FAKE_ARGOCD_PID=$!
for i in $(seq 1 20); do
  if curl -fsS "http://127.0.0.1:${FAKE_ARGOCD_PORT}/healthz" >/dev/null 2>&1; then break; fi
  [ "$i" -eq 20 ] && { log "fake-argocd-server not ready"; exit 1; }
  sleep 1
done

(cd "$BS_DIR" && \
  BACKSTAGE_AUTH_CONFIG="app-config.guest.yaml" \
  ARGOCD_URL="http://host.docker.internal:${FAKE_ARGOCD_PORT}" \
  ARGOCD_TOKEN="$FAKE_ARGOCD_TOKEN" \
  docker compose up -d --no-build --force-recreate backstage)
for i in $(seq 1 60); do
  if curl -fsS "$BS/.backstage/health/v1/readiness" > "$EVIDENCE_DIR/argocd-readiness.json" 2>/dev/null; then break; fi
  [ "$i" -eq 60 ] && { log "ArgoCD-mode Backstage not ready after 180s"; exit 1; }
  sleep 3
done

curl -fsS "$BS/api/auth/guest/refresh" -H 'X-Requested-With: XMLHttpRequest' > "$EVIDENCE_DIR/.guest-argo.json"
ARGO_GUEST_TOKEN=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["backstageIdentity"]["token"])' "$EVIDENCE_DIR/.guest-argo.json")
rm -f "$EVIDENCE_DIR/.guest-argo.json"
curl -fsS -H "Authorization: Bearer $ARGO_GUEST_TOKEN" \
  "$BS/api/backstage-community-argocd/find/name/retail-store-ui?expand=applications" \
  > "$EVIDENCE_DIR/argocd-find-ui.json"
python3 - "$EVIDENCE_DIR/argocd-find-ui.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
assert isinstance(data, list) and len(data) == 1, data
apps = data[0].get("applications", [])
assert len(apps) == 1 and apps[0]["metadata"]["name"] == "retail-store-ui", apps
assert apps[0]["status"]["sync"]["status"] == "Synced", apps[0]["status"]["sync"]
assert apps[0]["status"]["health"]["status"] == "Healthy", apps[0]["status"]["health"]
print("PASS argocd backend API returned retail-store-ui Synced/Healthy")
PY
(cd "$BS_DIR" && CI=1 E2E_ARGOCD_ENABLED=1 PLAYWRIGHT_URL="$BS" E2E_EVIDENCE_DIR="$EVIDENCE_DIR/screens" yarn test:e2e -g "argocd")
(cd "$BS_DIR" && docker compose logs --no-color > "$EVIDENCE_DIR/backstage-compose-argocd.log" 2>&1 || true)
kill "$FAKE_ARGOCD_PID" >/dev/null 2>&1 || true
wait "$FAKE_ARGOCD_PID" >/dev/null 2>&1 || true
FAKE_ARGOCD_PID=""
step_time argocd_e2e

log "5. EC2 auth layer (app-config.ec2.yaml, WITHOUT Argo CD config): readiness 200, guest rejected, GitHub OAuth 302, static service token"
EC2_CLIENT_ID="ci-dummy-github-client-id"
EC2_SERVICE_TOKEN="ci-dummy-service-token-1234567890"
(cd "$BS_DIR" && \
  BACKSTAGE_AUTH_CONFIG="app-config.ec2.yaml" \
  GITHUB_OAUTH_CLIENT_ID="$EC2_CLIENT_ID" \
  GITHUB_OAUTH_CLIENT_SECRET="ci-dummy-github-client-secret" \
  GITHUB_SCAFFOLDER_TOKEN="ci-dummy-scaffolder-token" \
  BACKSTAGE_SERVICE_TOKEN="$EC2_SERVICE_TOKEN" \
  docker compose up -d --no-build --force-recreate backstage)

for i in $(seq 1 60); do
  if curl -fsS "$BS/.backstage/health/v1/readiness" > "$EVIDENCE_DIR/ec2-readiness.json" 2>/dev/null; then break; fi
  [ "$i" -eq 60 ] && { log "EC2-mode Backstage not ready after 180s"; exit 1; }
  sleep 3
done

ec2_guest_code=$(curl -s -o /dev/null -w '%{http_code}' -H 'X-Requested-With: XMLHttpRequest' "$BS/api/auth/guest/refresh")
ec2_gh_headers=$(curl -s -D - -o /dev/null "$BS/api/auth/github/start?env=production" | tr -d '\r')
ec2_gh_code=$(printf '%s\n' "$ec2_gh_headers" | awk 'NR==1 {print $2}')
ec2_gh_location=$(printf '%s\n' "$ec2_gh_headers" | awk 'tolower($1)=="location:" {print $2; exit}')
ec2_proxy_noauth=$(curl -s -o /dev/null -w '%{http_code}' "$BS/api/proxy/compliance-engine/scores")
ec2_proxy_svc=$(curl -s -o "$EVIDENCE_DIR/ec2-proxy-scores.json" -w '%{http_code}' \
  -H "Authorization: Bearer $EC2_SERVICE_TOKEN" "$BS/api/proxy/compliance-engine/scores")

{
  echo "ec2 readiness: 200"
  echo "ec2 guest/refresh -> HTTP $ec2_guest_code"
  echo "ec2 github/start?env=production -> HTTP $ec2_gh_code Location=${ec2_gh_location%%\?*}"
  echo "ec2 proxy no-token -> HTTP $ec2_proxy_noauth"
  echo "ec2 proxy static-service-token -> HTTP $ec2_proxy_svc"
} | tee "$EVIDENCE_DIR/ec2-auth-checks.txt"

[ "$ec2_guest_code" != "200" ] || { log "FAIL: guest/refresh must be rejected in EC2 mode, got 200"; exit 1; }
[ "$ec2_gh_code" = "302" ] || { log "FAIL: github/start must redirect 302, got $ec2_gh_code"; exit 1; }
case "$ec2_gh_location" in
  https://github.com/login/oauth/authorize*client_id="$EC2_CLIENT_ID"*) ;;
  *) log "FAIL: unexpected GitHub OAuth Location: $ec2_gh_location"; exit 1 ;;
esac
[ "$ec2_proxy_noauth" = "401" ] || { log "FAIL: proxy without token must be 401 in EC2 mode, got $ec2_proxy_noauth"; exit 1; }
[ "$ec2_proxy_svc" = "200" ] || { log "FAIL: proxy with static service token must be 200 in EC2 mode, got $ec2_proxy_svc"; exit 1; }
step_time ec2_auth_checks
log "backstage-e2e PASS"
