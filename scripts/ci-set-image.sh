#!/usr/bin/env bash
# Ghi ECR registry + image tag của một service vào idp-gitops (CI gọi sau khi push).
#   scripts/ci-set-image.sh <service> <registry> <tag> [digest]
# Retail Store: apps/image-registry.yaml (registry) + apps/<svc>/values.yaml (tag)
# Golden Path (ECR_PREFIX=golden hoặc <service>=golden/<name>):
#   apps/image-registry.yaml (registry) + golden/<name>/values.yaml (tag)
# compliance-engine: compliance/compliance-engine/kustomization.yaml (images:)
# workload-b-excellent: experiments/workload-b-excellent/deployment.yaml, container
#   "app" = <registry>/retail-store/workload-b-excellent:<tag>@<digest> (digest bắt buộc:
#   build lại cùng commit cho image khác vì `apk upgrade`, nên ghim digest)
set -euo pipefail

svc="${1:?service}"
registry="${2:?registry}"
tag="${3:?tag}"
digest="${4:-}"
ecr_prefix="${ECR_PREFIX:-retail-store}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/idp-gitops"

command -v yq >/dev/null || { echo "yq is required"; exit 1; }

if [[ "$svc" == golden/* ]]; then
  ecr_prefix="golden"
  svc="${svc#golden/}"
fi

if [ "$ecr_prefix" = "golden" ]; then
  [[ "$svc" =~ ^[a-z][a-z0-9-]{0,28}[a-z0-9]$ ]] || { echo "invalid golden service name: $svc"; exit 1; }
  vf="$root/golden/$svc/values.yaml"
  [ -f "$vf" ] || { echo "missing Golden Path values file: $vf"; exit 1; }
  REGISTRY="$registry" yq -i '.image.registry = strenv(REGISTRY)' "$root/apps/image-registry.yaml"
  TAG="$tag" yq -i '.image.tag = strenv(TAG)' "$vf"
  echo "set golden/$svc -> $registry/golden/$svc:$tag"
  exit 0
fi

case "$svc" in
  ui|cart|catalog|orders|checkout)
    REGISTRY="$registry" yq -i '.image.registry = strenv(REGISTRY)' "$root/apps/image-registry.yaml"
    TAG="$tag" yq -i '.image.tag = strenv(TAG)' "$root/apps/$svc/values.yaml"
    ;;
  compliance-engine)
    NEWNAME="$registry/retail-store/compliance-engine" TAG="$tag" yq -i \
      '(.images[] | select(.name == "compliance-engine")) |= (.newName = strenv(NEWNAME) | .newTag = strenv(TAG))' \
      "$root/compliance/compliance-engine/kustomization.yaml"
    ;;
  workload-b-excellent)
    [[ "$digest" == sha256:* ]] || { echo "workload-b-excellent needs a sha256 digest"; exit 1; }
    # sed thay vì yq để giữ nguyên comment và căn lề của manifest; file chỉ có một
    # container nên chỉ có đúng một dòng image:.
    f="$root/experiments/$svc/deployment.yaml"
    [ "$(grep -c '^ *image: ' "$f")" = 1 ] || { echo "$f: expected exactly one image: line"; exit 1; }
    image="$registry/retail-store/$svc:$tag@$digest"
    sed -i -E "s|^( *image: ).*|\1${image}|" "$f"
    grep -qF "image: $image" "$f"
    echo "set $svc -> $image"; exit 0
    ;;
  *)
    echo "unknown service: $svc"; exit 1 ;;
esac
echo "set $svc -> $registry/retail-store/$svc:$tag"
