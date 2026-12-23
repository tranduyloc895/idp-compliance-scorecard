#!/usr/bin/env bash
# Render + kiểm schema mọi manifest GitOps (chạy trong CI; cần helm, kustomize, kubeconform).
# KHÔNG chạy trên máy dev (không cài helm/kubectl trên Windows).
#
#   1. helm lint + helm template chart microservice với values của từng app
#   2. kustomize build các thư mục kustomize
#   3. manifest thuần (databases, namespace, experiments, kube-bench, policies, argocd)
#   4. helm template chart upstream với values của repo (bắt version chart sai / values lỗi)
# Tất cả đưa qua kubeconform (K8s 1.35) có CRD schema (Argo CD, Kyverno, Trivy, Prometheus).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
G="$ROOT/idp-gitops"
OUT="${OUT_DIR:-$ROOT/.render}"
# Schema kubeconform (thư viện schema có thể chưa có bản mới nhất) và version
# truyền cho helm template (= cluster_version trong Terraform) tách riêng.
K8S_VERSION="${K8S_VERSION:-1.35.0}"
HELM_KUBE_VERSION="${HELM_KUBE_VERSION:-1.35.0}"
rm -rf "$OUT" && mkdir -p "$OUT/ours" "$OUT/upstream"

# CRD schema từ datree CRDs-catalog (pin theo commit qua CRDS_CATALOG_REF nếu cần).
CRDS_CATALOG_REF="${CRDS_CATALOG_REF:-main}"
KC=(kubeconform -strict -summary -kubernetes-version "$K8S_VERSION"
  -schema-location default
  -schema-location "https://raw.githubusercontent.com/datreeio/CRDs-catalog/${CRDS_CATALOG_REF}/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json")

echo "==> helm lint + template: charts/microservice"
for svc in ui cart catalog orders checkout; do
  helm lint "$G/charts/microservice" -f "$G/apps/image-registry.yaml" -f "$G/apps/$svc/values.yaml" --quiet
  helm template "$svc" "$G/charts/microservice" \
    -f "$G/apps/image-registry.yaml" -f "$G/apps/$svc/values.yaml" > "$OUT/ours/svc-$svc.yaml"
done
# ui phải là ClusterIP (không tạo ELB công khai)
if grep -A3 'kind: Service' "$OUT/ours/svc-ui.yaml" | grep -q 'type: LoadBalancer'; then
  echo "FAIL: ui Service must not be LoadBalancer"; exit 1
fi

echo "==> helm lint + template: Golden Path services (idp-gitops/golden/*)"
shopt -s nullglob
golden_count=0
for vf in "$G"/golden/*/values.yaml; do
  svc="$(basename "$(dirname "$vf")")"
  helm lint "$G/charts/microservice" -f "$G/apps/image-registry.yaml" -f "$vf" --quiet
  helm template "$svc" "$G/charts/microservice" \
    -f "$G/apps/image-registry.yaml" -f "$vf" > "$OUT/ours/golden-$svc.yaml"
  if grep -A3 'kind: Service' "$OUT/ours/golden-$svc.yaml" | grep -q 'type: LoadBalancer'; then
    echo "FAIL: golden/$svc Service must not be LoadBalancer"; exit 1
  fi
  echo "  ok   golden/$svc"
  golden_count=$((golden_count + 1))
done
shopt -u nullglob
[ "$golden_count" -eq 0 ] && echo "  (chưa có service trong idp-gitops/golden/)"

echo "==> kustomize build"
kustomize build "$G/compliance/compliance-engine" > "$OUT/ours/compliance-engine.yaml"
kustomize build "$G/platform/monitoring/dashboards" > "$OUT/ours/dashboards.yaml"
# Overlay dev hiện chưa có resource (placeholder) -> kustomize báo "empty"; chỉ build khi có nội dung.
if grep -qE '^(resources|patches|components):' "$G/environments/dev/kustomization.yaml"; then
  kustomize build "$G/environments/dev" > "$OUT/ours/env-dev.yaml"
else
  echo "  skip environments/dev (kustomization chưa có resources)"
fi

echo "==> plain manifests"
for d in apps/databases apps/namespace experiments platform/argocd platform/kube-bench platform/kyverno/policies argocd; do
  name="$(echo "$d" | tr '/' '-')"
  find "$G/$d" -name '*.y*ml' -print0 | sort -z | xargs -0 -I{} sh -c 'cat "{}"; echo; echo "---"' > "$OUT/ours/$name.yaml"
done
# Thêm newline + '---' giữa file: namespace.yml không có newline cuối file.
{ cat "$G/platform/monitoring/namespace.yml"; printf '
---
'; cat "$G/platform/monitoring/storageclass-gp3.yaml"; } > "$OUT/ours/monitoring-base.yaml"

echo "==> kubeconform (repo manifests, strict, CRD schemas required)"
"${KC[@]}" "$OUT"/ours/*.yaml

echo "==> upstream charts with repo values"
helm repo add argo https://argoproj.github.io/argo-helm >/dev/null
helm repo add kyverno https://kyverno.github.io/kyverno/ >/dev/null
helm repo add aqua https://aquasecurity.github.io/helm-charts/ >/dev/null
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null
helm repo add grafana https://grafana.github.io/helm-charts >/dev/null
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/ >/dev/null
helm repo add autoscaler https://kubernetes.github.io/autoscaler >/dev/null
helm repo update >/dev/null

# Version phải khớp với Application / Terraform; đọc từ file để không lệch.
ver() { grep -A3 "chart: $1" "$G/argocd/$2" | awk '/targetRevision:/ {print $2; exit}'; }
tfvar() { awk -v n="$1" '$0 ~ "variable \""n"\"" {f=1} f && /default/ {gsub(/"/,"",$3); print $3; exit}' "$ROOT/infrastructure/02-cluster-eks/variables.tf"; }

render() { # name chart version [values...]
  local name="$1" chart="$2" version="$3"; shift 3
  local args=()
  for v in "$@"; do args+=(-f "$v"); done
  echo "  - $chart@$version"
  helm template "$name" "$chart" --version "$version" --kube-version "$HELM_KUBE_VERSION" "${args[@]}" > "$OUT/upstream/$name.yaml"
}
render kyverno kyverno/kyverno "$(ver kyverno platform-kyverno-application.yml)" "$G/platform/kyverno/values.yaml"
render trivy-operator aqua/trivy-operator "$(ver trivy-operator platform-trivy-operator-application.yml)" "$G/platform/trivy-operator/values.yaml"
render kps prometheus-community/kube-prometheus-stack "$(ver kube-prometheus-stack platform-kps-application.yml)" "$G/platform/monitoring/values-kube-prometheus-stack.yaml"
render loki grafana/loki "$(ver loki platform-loki-application.yml)" "$G/platform/monitoring/values-loki.yaml"
render promtail grafana/promtail "$(ver promtail platform-promtail-application.yml)" "$G/platform/monitoring/values-promtail.yaml"
render metrics-server metrics-server/metrics-server "$(ver metrics-server platform-metrics-server-application.yml)" "$G/platform/metrics-server/values.yaml"
render cluster-autoscaler autoscaler/cluster-autoscaler "$(ver cluster-autoscaler platform-cluster-autoscaler-application.yml)" "$G/platform/cluster-autoscaler/values.yaml"
render argocd argo/argo-cd "$(tfvar argocd_chart_version)"
render argocd-apps argo/argocd-apps "$(tfvar argocd_apps_chart_version)"

echo "==> argocd-server-internal selector matches upstream argocd-server Service"
python3 - "$G/platform/argocd/service-internal-lb.yaml" "$OUT/upstream/argocd.yaml" <<'PY'
import sys, yaml
ours = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
ours_sel = ours["spec"]["selector"]
upstream_sel = None
for doc in yaml.safe_load_all(open(sys.argv[2], encoding="utf-8")):
    if isinstance(doc, dict) and doc.get("kind") == "Service" and doc.get("metadata", {}).get("name") == "argocd-server":
        upstream_sel = doc["spec"]["selector"]
        break
assert upstream_sel, "argocd-server Service not found in upstream argo-cd render"
assert ours_sel == upstream_sel, f"selector mismatch: ours={ours_sel} vs upstream={upstream_sel}"
print("  ok   argocd-server-internal selector:", ours_sel)
PY

echo "==> kyverno CRDs: no empty labels/annotations map"
# Map rỗng trong desired làm Argo CD (ServerSideApply/Server-Side Diff) đánh
# dấu CRD OutOfSync mãi (lab 2, 2026-12-02). Sửa qua values kyverno-api.
# Chart render dạng `  annotations:` rồi dòng sau `    {}`, hoặc cùng dòng.
empty_maps=$(awk '
  function flush() { if (crd && bad != "") print name ":" bad; crd=0; name=""; bad=""; prev="" }
  /^---/ { flush(); next }
  /^kind: CustomResourceDefinition/ { crd=1 }
  /^  name:/ && name == "" { name=$2 }
  /^  (labels|annotations): *\{\} *$/ { k=$1; sub(/:.*/, "", k); bad=bad " " k }
  /^    \{\} *$/ && prev != "" { bad=bad " " prev }
  { prev=""; if ($0 ~ /^  (labels|annotations): *$/) { prev=$1; sub(/:$/, "", prev) } }
  END { flush() }
' "$OUT/upstream/kyverno.yaml")
if [ -n "$empty_maps" ]; then
  echo "FAIL: CRD with empty metadata map:"; echo "$empty_maps"; exit 1
fi

echo "==> kubeconform (upstream renders, CRD có thể thiếu schema -> bỏ qua)"
# Không -strict: chart upstream có field thừa mà API server vẫn nhận (vd kyverno
# 3.2.6 RoleBinding kyverno:remove-configmap có roleRef.namespace). Manifest của
# repo ở trên vẫn kiểm strict.
KC_LAX=()
for arg in "${KC[@]}"; do [ "$arg" = "-strict" ] || KC_LAX+=("$arg"); done
"${KC_LAX[@]}" -ignore-missing-schemas "$OUT"/upstream/*.yaml

echo "==> third-party images exist (docker manifest inspect)"
# Quét cả chart upstream: lab 2026-11-16 gặp image bitnami/kubectl:1.28.5 (đã bị
# xoá) trong CronJob của Kyverno 3.2.6 mà bước này không bắt được khi chỉ quét ours/.
# Chỉ lấy image của container (containers/initContainers/ephemeralContainers) bằng
# cách đọc YAML có cấu trúc — tránh text trong ConfigMap/policy (vd "!*:latest").
python3 -c 'import yaml' 2>/dev/null || pip install --quiet pyyaml
imgs="$(python3 - "$OUT"/ours/*.yaml "$OUT"/upstream/*.yaml <<'PY' | sort -u | grep -v -e 'ECR_REGISTRY_NOT_SET' -e '^compliance-engine$' -e 'dkr.ecr' || true
import sys, yaml
def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("containers", "initContainers", "ephemeralContainers") and isinstance(v, list):
                for c in v:
                    if isinstance(c, dict) and isinstance(c.get("image"), str):
                        print(c["image"])
            walk(v)
    elif isinstance(o, list):
        for i in o:
            walk(i)
WORKLOADS = {"Pod", "Deployment", "StatefulSet", "DaemonSet", "ReplicaSet", "Job", "CronJob"}
OPERATOR_CRS = {"Prometheus", "Alertmanager", "ThanosRuler"}  # image ở spec.image
for f in sys.argv[1:]:
    for doc in yaml.safe_load_all(open(f, encoding="utf-8")):
        if not isinstance(doc, dict):
            continue
        if doc.get("kind") in WORKLOADS:
            walk(doc)
        elif doc.get("kind") in OPERATOR_CRS and isinstance((doc.get("spec") or {}).get("image"), str):
            print(doc["spec"]["image"])
PY
)"
image_exists() { # buildx imagetools làm phương án dự phòng: `docker manifest inspect`
  # báo sai với ecr-public.aws.com (redis của chart argo-cd 10.x) dù manifest tồn tại.
  docker manifest inspect "$1" >/dev/null 2>&1 || docker buildx imagetools inspect "$1" >/dev/null 2>&1
}
missing=0
for img in $imgs; do
  # Thử lại có giãn cách: public registry thỉnh thoảng lỗi tạm thời/rate limit
  # (PR #5: redis trên ecr-public.aws.com MISSING dù 2 run trước và registry API đều OK).
  ok=0
  for wait in 0 5 15; do
    sleep "$wait"
    if image_exists "$img"; then ok=1; break; fi
  done
  if [ "$ok" = 1 ]; then echo "  ok   $img"; else echo "  MISSING $img"; missing=1; fi
done
[ "$missing" -eq 0 ] || { echo "FAIL: image tag không tồn tại"; exit 1; }

echo "==> CPU/memory request vs allocatable (node_desired_size x t3.large ~1930m)"
# argocd-apps chỉ tạo Application (không có pod).
python3 "$ROOT/scripts/resource-requests.py" "$(tfvar node_desired_size)" "${NODE_ALLOC_CPU_M:-1930}" \
  "$OUT"/ours/*.yaml $(ls "$OUT"/upstream/*.yaml | grep -v argocd-apps)

echo "k8s-render-check: OK"
