#!/usr/bin/env bash
# Smoke test Compliance Engine KHÔNG cần cluster (chạy trong GitHub Actions).
#
#   1. docker compose up: API + PostgreSQL + Redis, DB trắng, COLLECTOR_MODE=fixtures
#   2. POST /api/v1/scans có body {} (cluster-wide) rồi poll tới completed
#   3. GET /scores, /scores/history, /findings có dữ liệu; scan + score valid (audit 5.2)
#   4. GET recommendation rule-based cho một finding Kyverno FAIL
#   5. Scan namespace compliance-test → 3 điểm workload A/B/C, điểm hạ tầng tách
#      riêng, và GET /scores vẫn trả điểm cluster-wide (audit 5.3)
#   6. Lưu response làm evidence (contract-check.mjs kiểm kiểu phía plugin)
#
# KHÔNG chạy trên máy dev Windows (quy ước dự án: không docker compose local).
#   EVIDENCE_DIR=... bash scripts/engine-smoke.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENGINE_DIR="$ROOT/compliance-engine"
EVIDENCE_DIR="${EVIDENCE_DIR:-$ROOT/engine-smoke-evidence}"
API="${API:-http://localhost:8000}"
NS_TEST="compliance-test"
mkdir -p "$EVIDENCE_DIR"

log() { printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*" | tee -a "$EVIDENCE_DIR/steps.log"; }
t0=$(date +%s)
step_time() { echo "$1=$(( $(date +%s) - t0 ))s" >> "$EVIDENCE_DIR/timings.txt"; }

cleanup() {
  (cd "$ENGINE_DIR" && docker compose logs --no-color > "$EVIDENCE_DIR/compose.log" 2>&1 || true)
  if [ "${KEEP_UP:-0}" != "1" ]; then
    (cd "$ENGINE_DIR" && docker compose down -v >/dev/null 2>&1 || true)
  fi
}
trap cleanup EXIT

# run_scan BODY OUT_PREFIX → in scan_id; poll tới completed (failed → exit 1)
run_scan() {
  local body="$1" prefix="$2" id status=""
  curl -fsS -X POST "$API/api/v1/scans" -H 'Content-Type: application/json' -d "$body" \
    > "$EVIDENCE_DIR/$prefix-trigger.json"
  id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["scan_id"])' "$EVIDENCE_DIR/$prefix-trigger.json")
  for _ in $(seq 1 60); do
    curl -fsS "$API/api/v1/scans/$id" > "$EVIDENCE_DIR/$prefix.json"
    status=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"])' "$EVIDENCE_DIR/$prefix.json")
    [ "$status" = "completed" ] && break
    [ "$status" = "failed" ] && { cat "$EVIDENCE_DIR/$prefix.json" >&2; exit 1; }
    sleep 2
  done
  [ "$status" = "completed" ] || { log "scan $id not completed: $status"; exit 1; }
  echo "$id"
}

log "docker compose up (fixtures mode, blank DB)"
(cd "$ENGINE_DIR" && docker compose down -v >/dev/null 2>&1 || true)
(cd "$ENGINE_DIR" && COLLECTOR_MODE=fixtures docker compose up -d --build)

log "waiting for /health"
for i in $(seq 1 60); do
  if curl -fsS "$API/health" > "$EVIDENCE_DIR/health.json" 2>/dev/null; then break; fi
  [ "$i" -eq 60 ] && { log "API not healthy after 120s"; exit 1; }
  sleep 2
done
step_time api_ready

log "GET /scores before any scan must be 404 (empty state)"
code=$(curl -s -o /dev/null -w '%{http_code}' "$API/api/v1/scores")
[ "$code" = "404" ] || { log "expected 404, got $code"; exit 1; }

log "POST /api/v1/scans with body {} (cluster-wide)"
scan_id=$(run_scan '{}' scan)
log "cluster scan $scan_id completed"
step_time scan_completed

log "GET scores / history / findings"
curl -fsS "$API/api/v1/scores" > "$EVIDENCE_DIR/scores.json"
curl -fsS "$API/api/v1/scores/history?limit=10" > "$EVIDENCE_DIR/history.json"
# total_findings của scan/score đếm check (PASS/FAIL); CVE là chi tiết (finding_type=vulnerability)
curl -fsS "$API/api/v1/findings?finding_type=check&limit=200" > "$EVIDENCE_DIR/findings.json"
curl -fsS "$API/api/v1/findings?finding_type=vulnerability&limit=1" > "$EVIDENCE_DIR/findings-vulnerability.json"
curl -fsS "$API/api/v1/findings?source=kyverno&status=fail&limit=50" > "$EVIDENCE_DIR/findings-kyverno-fail.json"

python3 - "$EVIDENCE_DIR" <<'PY'
import json, sys, pathlib
d = pathlib.Path(sys.argv[1])
scan = json.loads((d / "scan.json").read_text())
scores = json.loads((d / "scores.json").read_text())
data = json.loads((d / "findings.json").read_text())["data"]
assert scan["total_findings"] > 0, "scan has no findings"
assert data["total"] == scan["total_findings"], (data["total"], scan["total_findings"])
vulns = json.loads((d / "findings-vulnerability.json").read_text())["data"]
assert vulns["total"] > 0, "no CVE detail findings (finding_type=vulnerability)"
# Audit 5.2: scan đủ 3 nguồn → hợp lệ
assert scan["valid"] is True, scan
assert {k: v["status"] for k, v in scan["sources"].items()} == {
    "kyverno": "ok", "trivy": "ok", "kube-bench": "ok"}, scan["sources"]
sources = {f["source"] for f in data["findings"]}
assert sources == {"kyverno", "trivy", "kube-bench"}, sources
workloads = {f["workload_name"] for f in data["findings"] if f["workload_name"]}
for w in ("workload-a-poor", "workload-b-excellent", "workload-c-fair"):
    assert w in workloads, f"no finding attributed to workload {w}: {workloads}"
assert scores["scope"] == "cluster" and scores["namespace"] is None, scores
assert scores["valid"] is True and scores["coverage"] == 1.0, scores
assert all(dm["status"] == "ok" for dm in scores["domains"]), scores["domains"]
assert 0 <= scores["overall_score"] <= 100
print(f"scan={scan['scan_id']} findings={scan['total_findings']} score={scores['overall_score']} "
      f"({scores['classification']}) coverage={scores['coverage']} valid={scores['valid']}")
fail = json.loads((d / "findings-kyverno-fail.json").read_text())["data"]["findings"]
assert fail, "no kyverno FAIL finding"
(d / "rec-target.txt").write_text(str(fail[0]["id"]))
PY

rec_id=$(cat "$EVIDENCE_DIR/rec-target.txt")
log "GET rule-based recommendation for finding $rec_id"
curl -fsS "$API/api/v1/findings/$rec_id/recommendation" > "$EVIDENCE_DIR/recommendation.json"
python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["type"]=="rule_based" and r["rule_id"], r; print("rule:", r["rule_id"])' \
  "$EVIDENCE_DIR/recommendation.json"
python3 - "$EVIDENCE_DIR/recommendation.json" <<'PY'
import json, sys
diff = json.load(open(sys.argv[1]))["diff"]
# Fixture có workloads.json nên engine phải so được với cấu hình đang chạy.
assert diff["status"] in ("changed", "unchanged"), diff
print("diff:", diff["status"])
PY
log "GET /metrics"
curl -fsS "$API/metrics" > "$EVIDENCE_DIR/metrics.txt"
grep -q '^compliance_scans_total{result="valid"} 1.0' "$EVIDENCE_DIR/metrics.txt"
grep -q '^compliance_score{scope="cluster"' "$EVIDENCE_DIR/metrics.txt"
step_time recommendation

# ── Audit 5.3: điểm theo workload + tách điểm hạ tầng ───────────────────────
log "POST /api/v1/scans {\"namespace\": \"$NS_TEST\"}"
ns_scan_id=$(run_scan "{\"namespace\": \"$NS_TEST\"}" scan-namespace)
log "namespace scan $ns_scan_id completed"
curl -fsS "$API/api/v1/scores" > "$EVIDENCE_DIR/scores-after-ns-scan.json"
curl -fsS "$API/api/v1/scores/$NS_TEST" > "$EVIDENCE_DIR/scores-namespace.json"
curl -fsS "$API/api/v1/scores/workloads?namespace=$NS_TEST" > "$EVIDENCE_DIR/workloads.json"
curl -fsS "$API/api/v1/scores/infrastructure" > "$EVIDENCE_DIR/infrastructure.json"
for w in workload-a-poor workload-b-excellent workload-c-fair; do
  curl -fsS "$API/api/v1/findings?scan_id=$ns_scan_id&workload=$w&finding_type=check&limit=200" > "$EVIDENCE_DIR/findings-$w.json"
done

python3 - "$EVIDENCE_DIR" "$scan_id" "$ns_scan_id" <<'PY'
import json, sys, pathlib
from collections import Counter
d, cluster_scan, ns_scan = pathlib.Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
load = lambda n: json.loads((d / n).read_text())

after = load("scores-after-ns-scan.json")
assert after["scan_id"] == cluster_scan and after["scope"] == "cluster", (
    "GET /scores must keep returning the cluster-wide score, not the namespace scan", after["scan_id"], after["scope"])

ns = load("scores-namespace.json")
assert ns["scope"] == "namespace" and ns["scan_id"] == ns_scan, ns
assert "kube-bench" not in ns["source_counts"], ns["source_counts"]

infra = load("infrastructure.json")
assert infra["scope"] == "infrastructure" and infra["namespace"] is None, infra
assert set(infra["source_counts"]) == {"kube-bench"}, infra["source_counts"]

wl = load("workloads.json")
assert wl["scan_id"] == ns_scan, wl
by = {w["workload_name"]: w for w in wl["workloads"]}
assert set(by) == {"workload-a-poor", "workload-b-excellent", "workload-c-fair"}, set(by)
rows = []
for name in ("workload-a-poor", "workload-c-fair", "workload-b-excellent"):
    w = by[name]
    assert w["scope"] == "workload" and w["valid"] is True, w
    assert "kube-bench" not in w["source_counts"], w["source_counts"]
    fs = load(f"findings-{name}.json")["data"]
    per_src = Counter(f["source"] for f in fs["findings"])
    assert fs["total"] == w["total_findings"], (name, fs["total"], w["total_findings"])
    rows.append(f"| {name} | {w['overall_score']} | {w['classification']} | {w['coverage']} | "
                f"{per_src.get('kyverno', 0)} | {per_src.get('trivy', 0)} |")
a, c, b = (by[n]["overall_score"] for n in ("workload-a-poor", "workload-c-fair", "workload-b-excellent"))
assert a < c < b, f"expected A < C < B, got A={a} C={c} B={b}"

table = "\n".join([
    f"scan {ns_scan} (namespace compliance-test, fixtures — dữ liệu mô phỏng)",
    "",
    "| workload | score | class | coverage | kyverno | trivy |",
    "|---|---|---|---|---|---|",
    *rows,
    "",
    f"infrastructure: score={infra['overall_score']} kube-bench={infra['source_counts'].get('kube-bench', 0)}",
])
(d / "scores-abc.md").write_text(table + "\n")
print(table)
PY
step_time workloads

log "engine-smoke: OK (evidence in $EVIDENCE_DIR)"
