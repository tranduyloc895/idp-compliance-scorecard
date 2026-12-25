"""
Chuẩn bị thực nghiệm bản vá phiên bản 2 (xem docs/experiments/patch-v2.md). Không gọi Gemini.

  samples  Dựng sample-findings-patch-v2.json: 9 mẫu cũ (tuned) + 25 mẫu held-out, kèm ngữ
           cảnh workload do chính code của engine sinh từ manifest trong repo.
  merge    Gộp nhiều raw_outputs.json thành một, đổi tên phương án: --add <file>:<cũ>=<mới>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

_ENGINE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = _ENGINE_ROOT.parent
sys.path.insert(0, str(_ENGINE_ROOT))

from app.collector.workloads import summarize_workload  # noqa: E402
from app.normalizer.mapper import NormalizerMapper  # noqa: E402

SAMPLES_V1 = REPO_ROOT / "docs" / "experiments" / "sample-findings-20.json"
SAMPLES_V2 = REPO_ROOT / "docs" / "experiments" / "sample-findings-patch-v2.json"
POLICIES = REPO_ROOT / "idp-gitops" / "platform" / "kyverno" / "policies"
LAB6 = REPO_ROOT / "docs" / "evidence" / "aws" / "20261223T033000Z-lab6"

TUNED_MANIFESTS = {
    "workload-a-poor": "idp-gitops/experiments/workload-a-poor/deployment.yaml",
    "workload-c-fair": "idp-gitops/experiments/workload-c-fair/deployment.yaml",
}
_COMMON = (
    "require-run-as-non-root",
    "disallow-privilege-escalation",
    "drop-all-capabilities",
    "require-read-only-rootfs",
    "require-labels",
    "require-probes",
)
HELD_OUT = {
    "checkout-redis": _COMMON,
    "orders-postgres": _COMMON,
    "catalog-mysql": _COMMON,
    "cart-dynamodb": (*_COMMON, "disallow-latest-tag"),
}


def _digests() -> dict[str, str]:
    """Digest thật do Trivy ghi ở lab 6, theo tên workload."""
    out: dict[str, str] = {}
    for name in ("vulnreports-compliance-test.json", "vulnreports-retail-store.json"):
        for item in json.loads((LAB6 / name).read_text(encoding="utf-8-sig"))["items"]:
            replicaset = item["metadata"]["labels"]["trivy-operator.resource.name"]
            out[replicaset.rsplit("-", 1)[0]] = item["report"]["artifact"]["digest"]
    return out


def _policy(name: str) -> dict[str, Any]:
    return next(yaml.safe_load_all((POLICIES / f"{name}.yaml").read_text(encoding="utf-8")))


def _context(manifest: str, digest: str) -> tuple[dict[str, Any], dict[str, Any]]:
    obj = next(yaml.safe_load_all((REPO_ROOT / manifest).read_text(encoding="utf-8")))
    spec = summarize_workload(obj)
    container = spec["containers"][0]
    return obj, {
        "container_name": container["name"],
        "image": container["image"],
        "image_digest": digest,
        "workload_spec": spec,
    }


def build_samples() -> dict[str, Any]:
    digests = _digests()
    findings: list[dict[str, Any]] = []
    for s in json.loads(SAMPLES_V1.read_text(encoding="utf-8"))["findings"][:9]:
        manifest = TUNED_MANIFESTS[s["workload_name"]]
        _, ctx = _context(manifest, digests[s["workload_name"]])
        findings.append({**s, "split": "tuned", "manifest": manifest, "raw_metadata": {**s["raw_metadata"], **ctx}})

    mapper = NormalizerMapper()
    n = 0
    for workload, policies in HELD_OUT.items():
        manifest = f"idp-gitops/apps/databases/{workload}/deployment.yaml"
        obj, ctx = _context(manifest, digests[workload])
        namespace = obj["metadata"]["namespace"]
        for policy in policies:
            n += 1
            doc = _policy(policy)
            ann = doc["metadata"]["annotations"]
            message = doc["spec"]["rules"][-1]["validate"]["message"]
            findings.append(
                {
                    "sample_id": f"H{n:02d}",
                    "group": f"held_out_{workload}",
                    "split": "held_out",
                    "manifest": manifest,
                    "finding_id": mapper._make_finding_id("KYV", policy, namespace, f"Deployment/{workload}"),
                    "source": "kyverno",
                    "category": ann["policies.kyverno.io/category"].lower().replace(" ", "_"),
                    "severity": ann["policies.kyverno.io/severity"],
                    "status": "fail",
                    "finding_type": "check",
                    "resource": {"kind": "Deployment", "name": workload, "namespace": namespace},
                    "workload_kind": "Deployment",
                    "workload_name": workload,
                    "title": f"Policy violation: {policy}",
                    "description": f"validation error: {message}",
                    "raw_metadata": {"policy": policy, **ctx},
                }
            )
    return {
        "dataset": "patch-v2",
        "notes": "S01-S09 (tuned) đã dùng để sửa rule/prompt. H01-H25 (held_out) chưa từng dùng khi sửa.",
        "count": len(findings),
        "findings": findings,
    }


def merge(specs: list[str]) -> list[dict[str, Any]]:
    """`path:old=new` — lấy các dòng của phương án `old` trong file, đổi tên thành `new`."""
    wanted = {f["sample_id"] for f in json.loads(SAMPLES_V2.read_text(encoding="utf-8"))["findings"]}
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    for spec in specs:
        path, rename = spec.rsplit(":", 1)
        old, new = rename.split("=")
        for r in json.loads(Path(path).read_text(encoding="utf-8")):
            if r["approach"] != old or r["sample_id"] not in wanted:
                continue
            key = (r["sample_id"], new, int(r["run"]))
            if key in seen:
                raise SystemExit(f"Duplicate row {key} from {path}")
            seen.add(key)
            rows.append({**r, "approach": new})
    return rows


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Prepare the patch v2 experiment (no Gemini calls)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("samples")
    m = sub.add_parser("merge")
    m.add_argument("--add", action="append", required=True, metavar="PATH:OLD=NEW")
    m.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)

    out, data = (SAMPLES_V2, build_samples()) if args.cmd == "samples" else (args.out, merge(args.add))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
