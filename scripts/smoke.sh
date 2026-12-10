#!/usr/bin/env bash
# Smoke test trên EKS thật (sau aws-up):
#   - mọi Argo CD Application Healthy
#   - có PolicyReport, VulnerabilityReport (compliance-test) và kết quả kube-bench
#   - scan namespace compliance-test -> scan valid (audit 5.2), 3 điểm workload A/B/C
#     riêng + điểm hạ tầng tách riêng (audit 5.3), thứ hạng A < C < B và ngưỡng
#     A < 60, B >= 90 (phương án P2 chấm Supply Chain, chốt 2026-12-10),
#     finding theo nguồn -> scores-abc.md -> rule recommendation cho finding của A
#   - evidence (scan ID, timestamp, image digest, thời gian từng bước) -> docs/evidence/aws/
#
#   bash scripts/smoke.sh
#
# Gọi API từ BÊN TRONG pod compliance-engine (kubectl exec + python) nên không
# cần port-forward hay LB công khai.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
parse_common_flags "$@"
REPORT_TIMEOUT="${REPORT_TIMEOUT:-1200}"
NS_TEST="compliance-test"
WORKLOADS=(workload-a-poor workload-b-excellent workload-c-fair)

init_aws_context
evidence_init "smoke"
init_kubectl
fail=0
check() { if eval "$2"; then log "PASS $1"; echo "PASS $1" >> "$EVIDENCE_DIR/result.txt"; else warn "FAIL $1"; echo "FAIL $1" >> "$EVIDENCE_DIR/result.txt"; fail=1; fi; }

api() { # api METHOD PATH [JSON]
  kc -n compliance exec deploy/compliance-engine -c compliance-engine -- python -c '
import sys, urllib.request
m, p = sys.argv[1], sys.argv[2]
data = sys.argv[3].encode() if len(sys.argv) > 3 else None
req = urllib.request.Request("http://localhost:8000" + p, data=data, method=m,
                             headers={"Content-Type": "application/json"})
try:
    print(urllib.request.urlopen(req, timeout=30).read().decode())
except urllib.error.HTTPError as e:
    print(e.read().decode()); sys.exit(22)
' "$@"
}

# ── 1. Argo CD ───────────────────────────────────────────────────────────────
kc -n argocd get applications.argoproj.io \
  -o custom-columns=NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status --no-headers \
  > "$EVIDENCE_DIR/argocd-apps.txt"
check "argocd: all Applications Synced+Healthy" \
  "[ -s '$EVIDENCE_DIR/argocd-apps.txt' ] && ! awk '\$2!=\"Synced\" || \$3!=\"Healthy\"' '$EVIDENCE_DIR/argocd-apps.txt' | grep -q ."
timing argocd

# ── 2. Workload A/B/C Ready ─────────────────────────────────────────────────
for w in "${WORKLOADS[@]}"; do
  check "workload $w available" "kc -n $NS_TEST wait --for=condition=Available deploy/$w --timeout=300s >/dev/null"
done
kc -n "$NS_TEST" get pods -o wide > "$EVIDENCE_DIR/pods-compliance-test.txt" || true

# ── 3. Scanner reports ──────────────────────────────────────────────────────
log "kube-bench: chạy job từ CronJob"
job="kube-bench-smoke-$(date +%s)"
kc -n monitoring create job "$job" --from=cronjob/kube-bench >/dev/null
check "kube-bench job completed" "kc -n monitoring wait --for=condition=complete job/$job --timeout=600s >/dev/null"
check "kube-bench ConfigMap has results" \
  "[ \"\$(kc -n monitoring get configmap kube-bench-results -o jsonpath='{.data.results\.json}' | head -c 1)\" = '{' ] || [ \"\$(kc -n monitoring get configmap kube-bench-results -o jsonpath='{.data.results\.json}' | head -c 1)\" = '[' ]"

log "Chờ PolicyReport và VulnerabilityReport cho $NS_TEST (tối đa ${REPORT_TIMEOUT}s)"
deadline=$(( $(date +%s) + REPORT_TIMEOUT ))
while :; do
  pr=$(kc -n "$NS_TEST" get policyreports.wgpolicyk8s.io --no-headers 2>/dev/null | grep -c . || true)
  vr=$(kc -n "$NS_TEST" get vulnerabilityreports.aquasecurity.github.io --no-headers 2>/dev/null | grep -c . || true)
  log "  PolicyReport=$pr VulnerabilityReport=$vr"
  [ "$pr" -ge 3 ] && [ "$vr" -ge 3 ] && break
  [ "$(date +%s)" -gt "$deadline" ] && break
  sleep 30
done
check "PolicyReport >= 3 in $NS_TEST" "[ '$pr' -ge 3 ]"
check "VulnerabilityReport >= 3 in $NS_TEST" "[ '$vr' -ge 3 ]"
timing reports

# ── 4. Scan -> score/findings -> recommendation ─────────────────────────────
api GET /health > "$EVIDENCE_DIR/health.json" || true
api POST /api/v1/scans "{\"namespace\": \"$NS_TEST\"}" > "$EVIDENCE_DIR/scan-trigger.json"
scan_id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["scan_id"])' "$EVIDENCE_DIR/scan-trigger.json")
log "scan_id=$scan_id"
status=""
for _ in $(seq 1 60); do
  api GET "/api/v1/scans/$scan_id" > "$EVIDENCE_DIR/scan.json"
  status=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"])' "$EVIDENCE_DIR/scan.json")
  [ "$status" = "completed" ] || [ "$status" = "failed" ] && break
  sleep 5
done
check "scan $scan_id completed" "[ '$status' = completed ]"
timing scan

api GET "/api/v1/scores/$NS_TEST" > "$EVIDENCE_DIR/scores.json" || true
api GET "/api/v1/scores/workloads?namespace=$NS_TEST&scan_id=$scan_id" > "$EVIDENCE_DIR/workloads.json" || true
api GET "/api/v1/scores/infrastructure" > "$EVIDENCE_DIR/infrastructure.json" || true
api GET "/api/v1/findings?scan_id=$scan_id&source=kyverno&status=fail&limit=200" > "$EVIDENCE_DIR/findings-kyverno-fail.json" || true
# Lấy đủ mọi trang (limit tối đa 200): lab 2026-12-07 file CVE của B bị cắt ở 200/279.
fetch_all() { # fetch_all PATH?QUERY OUT
  local q="$1" out="$2" off=0 total
  : > "$out.pages"
  while :; do
    api GET "${q}&limit=200&offset=$off" >> "$out.pages" || break
    echo >> "$out.pages"
    total=$(tail -n 2 "$out.pages" | head -n 1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["total"])' 2>/dev/null || echo 0)
    off=$((off + 200))
    [ "$off" -lt "$total" ] || break
  done
  python3 - "$out.pages" > "$out" <<'PY' || true
import json, sys
pages = [json.loads(l)["data"] for l in open(sys.argv[1]) if l.strip()]
fs = [f for p in pages for f in p["findings"]]
print(json.dumps({"cached": False, "data": {"total": pages[0]["total"] if pages else 0,
                  "limit": len(fs), "offset": 0, "findings": fs}}))
PY
  rm -f "$out.pages"
}
for w in "${WORKLOADS[@]}"; do
  api GET "/api/v1/findings?scan_id=$scan_id&workload=$w&source=kyverno&limit=200" > "$EVIDENCE_DIR/findings-$w-kyverno.json" || true
  # Check theo image (được chấm) và CVE chi tiết (không chấm) tách file
  api GET "/api/v1/findings?scan_id=$scan_id&workload=$w&source=trivy&finding_type=check&limit=200" > "$EVIDENCE_DIR/findings-$w-trivy.json" || true
  fetch_all "/api/v1/findings?scan_id=$scan_id&workload=$w&source=trivy&finding_type=vulnerability" "$EVIDENCE_DIR/findings-$w-trivy-cves.json"
done
api GET "/api/v1/findings?scan_id=$scan_id&source=kube-bench&limit=200" > "$EVIDENCE_DIR/findings-kube-bench.json" || true

# Audit 5.2: scan chỉ hợp lệ khi Kyverno + Trivy có dữ liệu cho namespace
check "scan $scan_id valid (kyverno+trivy ok)" "python3 - '$EVIDENCE_DIR' <<'PY'
import json, sys, pathlib
s = json.loads((pathlib.Path(sys.argv[1]) / 'scan.json').read_text())
print('valid', s.get('valid'), {k: v.get('status') for k, v in s.get('sources', {}).items()})
sys.exit(0 if s.get('valid') is True else 1)
PY"

# Audit 5.3: 3 điểm workload riêng, đủ dữ liệu, kube-bench tách sang điểm hạ tầng.
# Bảng điểm + số finding theo nguồn → scores-abc.md (evidence cho DoD 4).
python3 - "$EVIDENCE_DIR" "$scan_id" <<'PY' || true
import json, sys, pathlib
d, scan_id = pathlib.Path(sys.argv[1]), sys.argv[2]
def load(n):
    try:
        return json.loads((d / n).read_text())
    except Exception:
        return {}
def total(n):
    return load(n).get("data", {}).get("total", "?")
by = {w.get("workload_name"): w for w in load("workloads.json").get("workloads", [])}
infra = load("infrastructure.json")
rows = []
for name in ("workload-a-poor", "workload-b-excellent", "workload-c-fair"):
    w = by.get(name, {})
    doms = " ".join(f"{x['domain'].split('_')[0]}={x['score'] if x['score'] is not None else x['status']}"
                    for x in w.get("domains", []) if x.get("status") != "not_applicable")
    rows.append(f"| {name} | {w.get('overall_score')} | {w.get('classification')} | {w.get('coverage')} | "
                f"{w.get('valid')} | {total(f'findings-{name}-kyverno.json')} | {total(f'findings-{name}-trivy.json')} | "
                f"{total(f'findings-{name}-trivy-cves.json')} | {doms} |")
lines = [
    f"scan_id={scan_id} namespace=compliance-test",
    "",
    "| workload | score | class | coverage | valid | kyverno | trivy check | CVE (không chấm) | domains |",
    "|---|---|---|---|---|---|---|---|---|",
    *rows,
    "",
    f"infrastructure: score={infra.get('overall_score')} class={infra.get('classification')} "
    f"valid={infra.get('valid')} kube-bench findings={total('findings-kube-bench.json')} "
    f"source_counts={infra.get('source_counts')}",
]
(d / "scores-abc.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
PY

check "3 workload scores (A/B/C), each valid, no kube-bench" "python3 - '$EVIDENCE_DIR' <<'PY'
import json, sys, pathlib
d = pathlib.Path(sys.argv[1])
ws = {w['workload_name']: w for w in json.loads((d / 'workloads.json').read_text())['workloads']}
want = {'workload-a-poor', 'workload-b-excellent', 'workload-c-fair'}
bad = [n for n in want if n not in ws or not ws[n]['valid'] or 'kube-bench' in ws[n]['source_counts']]
print('workloads', sorted(ws), 'bad', bad)
sys.exit(0 if not bad else 1)
PY"
check "each workload has Kyverno results (Trivy coverage is in valid)" "python3 - '$EVIDENCE_DIR' <<'PY'
import json, sys, pathlib
d = pathlib.Path(sys.argv[1])
miss = []
for w in ('workload-a-poor', 'workload-b-excellent', 'workload-c-fair'):
    if json.loads((d / f'findings-{w}-kyverno.json').read_text())['data']['total'] == 0:
        miss.append(w + ':kyverno')
print('missing', miss)
sys.exit(0 if not miss else 1)
PY"
check "infrastructure score from kube-bench only" "python3 - '$EVIDENCE_DIR' <<'PY'
import json, sys, pathlib
i = json.loads((pathlib.Path(sys.argv[1]) / 'infrastructure.json').read_text())
print(i.get('scope'), i.get('source_counts'), i.get('valid'))
sys.exit(0 if i.get('scope') == 'infrastructure' and i.get('valid') and 'kube-bench' in i.get('source_counts', {}) else 1)
PY"
check "ranking A < C < B" "python3 - '$EVIDENCE_DIR' <<'PY'
import json, sys, pathlib
ws = {w['workload_name']: w['overall_score'] for w in json.loads((pathlib.Path(sys.argv[1]) / 'workloads.json').read_text())['workloads']}
a, b, c = ws.get('workload-a-poor'), ws.get('workload-b-excellent'), ws.get('workload-c-fair')
print('A', a, 'C', c, 'B', b)
sys.exit(0 if None not in (a, b, c) and a < c < b else 1)
PY"
check "thresholds A < 60, B >= 90" "python3 - '$EVIDENCE_DIR' <<'PY'
import json, sys, pathlib
ws = {w['workload_name']: w['overall_score'] for w in json.loads((pathlib.Path(sys.argv[1]) / 'workloads.json').read_text())['workloads']}
a, b = ws.get('workload-a-poor'), ws.get('workload-b-excellent')
print('A', a, 'B', b)
sys.exit(0 if None not in (a, b) and a < 60 and b >= 90 else 1)
PY"

rec_id=$(python3 -c '
import json,sys
fs=json.load(open(sys.argv[1]))["data"]["findings"]
c=[f["id"] for f in fs if f.get("workload_name")=="workload-a-poor"]
print(c[0] if c else "")' "$EVIDENCE_DIR/findings-kyverno-fail.json" || true)
if [ -n "$rec_id" ]; then
  api GET "/api/v1/findings/$rec_id/recommendation" > "$EVIDENCE_DIR/recommendation.json" || true
fi
check "rule recommendation for a Kyverno FAIL of workload A" "[ -n '$rec_id' ] && grep -q '\"rule_based\"' '$EVIDENCE_DIR/recommendation.json'"
timing recommendation

# ── 5. Evidence ─────────────────────────────────────────────────────────────
{
  echo "scan_id=$scan_id"
  echo "finished_at=$(date -u +%FT%TZ)"
  echo "cluster=$CLUSTER_NAME account=$ACCOUNT_ID region=$AWS_REGION"
  echo "git_commit=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
} > "$EVIDENCE_DIR/meta.txt"
kc get pods -A -o jsonpath='{range .items[*]}{.metadata.namespace}{"\t"}{.metadata.name}{"\t"}{range .status.containerStatuses[*]}{.imageID}{" "}{end}{"\n"}{end}' \
  > "$EVIDENCE_DIR/image-digests.tsv" 2>/dev/null || true
python3 - "$EVIDENCE_DIR" <<'PY' || true
import json, sys, pathlib
d = pathlib.Path(sys.argv[1])
try:
    s = json.loads((d / "scores.json").read_text())
    print(f"namespace score={s.get('overall_score')} classification={s.get('classification')} "
          f"coverage={s.get('coverage')} valid={s.get('valid')}")
except Exception as e:
    print("scores.json unreadable:", e)
PY

if [ "$fail" -ne 0 ]; then
  collect_diagnostics
  warn "smoke: FAIL (xem $EVIDENCE_DIR/result.txt)"
  exit 1
fi
log "smoke: PASS (evidence $EVIDENCE_DIR)"
