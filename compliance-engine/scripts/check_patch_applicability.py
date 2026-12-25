"""
Đo khách quan khả năng áp dụng của bản vá đã lưu (audit 5.4, Buổi 8 PR 2).

Đọc `raw_outputs.json` của thực nghiệm 2026-12-22 (KHÔNG gọi Gemini) và cho từng bản vá
của 9 mẫu Kyverno S01-S09 đi qua 4 bước, dừng ở bước đầu tiên bị trượt:

  1. parse    YAML đọc được và có nội dung.
  2. api      API server nhận: `kubectl patch --type strategic --dry-run=server`.
  3. policy   Policy mục tiêu từ fail sang pass, không policy nào đang pass thành fail.
  4. runtime  Áp thật: Deployment Available và không restart trong thời gian quan sát.

Định nghĩa chốt trước khi chạy: "áp dụng được" = qua cả 4 bước. Lý do: neo 1 điểm của
`docs/experiments/ai-rubric.md` coi bản vá làm hỏng workload là không áp dụng được.
Tỷ lệ qua bước 3 luôn được báo kèm.

Bản vá chỉ gồm comment (hướng dẫn, không đề xuất YAML) được đếm riêng là `declined`:
không tính là áp dụng được, cũng không tính là bản vá hỏng.

`--samples` dùng bộ mẫu có `manifest` và `split` (docs/experiments/patch-v2.md) thay cho
9 mẫu mặc định.

Với S10-S15 (Trivy) chỉ kiểm image tag đề xuất có tồn tại trên registry, báo bảng riêng.

Chỉ chạy trên cluster `kind`: context không bắt đầu bằng `kind-` bị từ chối.

    python compliance-engine/scripts/check_patch_applicability.py \
        --context kind-patch-check --out-dir out
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import re
import secrets
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_OUTPUTS = REPO_ROOT / "docs" / "evidence" / "ai" / "20261222-rubric" / "raw_outputs.json"
EXPERIMENTS = REPO_ROOT / "idp-gitops" / "experiments"
POLICIES = REPO_ROOT / "idp-gitops" / "platform" / "kyverno" / "policies"

BASELINES = {
    "workload-a-poor": EXPERIMENTS / "workload-a-poor" / "deployment.yaml",
    "workload-c-fair": EXPERIMENTS / "workload-c-fair" / "deployment.yaml",
}
KYVERNO_SAMPLES = {f"S0{i}": "workload-a-poor" for i in range(1, 8)} | {
    "S08": "workload-c-fair",
    "S09": "workload-c-fair",
}
TRIVY_SAMPLES = tuple(f"S{i}" for i in range(10, 16))
APPROACHES = ("rule_based", "ai_basic", "ai_context_enriched", "rule_v1", "rule_v2", "ai_context_v1", "ai_context_v2")
DECLINED = "no patch proposed (guidance only)"
# Secret mà các database trong repo cần; giá trị sinh ngẫu nhiên cho mỗi namespace.
SECRETS = {"catalog-mysql-secret": ("password", "root-password"), "orders-postgres-secret": ("password",)}
STAGES = ("parse", "api", "policy", "runtime")

_INFRA_ERROR_RE = re.compile(
    r"toomanyrequests|rate limit|i/o timeout|TLS handshake|connection refused|connection reset|"
    r"no such host|temporary failure|deadline exceeded|503 Service|502 Bad|500 Internal",
    re.IGNORECASE,
)
_NOT_FOUND_RE = re.compile(
    r"not found|no such manifest|manifest unknown|access to the resource is denied|"
    r"insufficient_scope|authorization failed|repository does not exist",
    re.IGNORECASE,
)


class InfraError(RuntimeError):
    """Lỗi hạ tầng đo (mạng, registry, công cụ) — không được tính là lỗi của bản vá."""


@dataclass
class PatchResult:
    sample_id: str
    approach: str
    run: int
    workload: str
    policy: str
    namespace: str = "compliance-test"
    split: str = "all"
    parse: str = "not_run"  # pass | fail | not_run | infra_error
    api: str = "not_run"
    policy_fixed: str = "not_run"
    runtime: str = "not_run"
    failed_stage: str = ""
    reason: str = ""
    regressions: list[str] = field(default_factory=list)
    api_warnings: str = ""
    image_ids: str = ""

    def stage(self, name: str) -> str:
        return self.policy_fixed if name == "policy" else getattr(self, name)

    @property
    def infra_error(self) -> bool:
        return any(self.stage(s) == "infra_error" for s in STAGES)

    @property
    def declined(self) -> bool:
        return self.failed_stage == "parse" and self.reason == DECLINED

    @property
    def applicable(self) -> bool:
        return all(self.stage(s) == "pass" for s in STAGES)


# --------------------------------------------------------------------------- hàm thuần


def policy_from_finding_id(finding_id: str) -> str:
    """`KYV-require-probes-70cc79e8` -> `require-probes`."""
    m = re.fullmatch(r"KYV-(.+)-[0-9a-f]{8}", finding_id)
    if not m:
        raise ValueError(f"Not a Kyverno finding id: {finding_id}")
    return m.group(1)


def select_patch_doc(yaml_text: str | None) -> dict[str, Any]:
    """Lấy document dùng làm patch: Deployment, hoặc mảnh YAML không ghi `kind`."""
    if not (yaml_text or "").strip():
        raise ValueError("empty patch")
    try:
        docs = [d for d in yaml.safe_load_all(yaml_text) if d is not None]
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid YAML: {' '.join(str(exc).split())[:200]}") from exc
    if not docs:
        raise ValueError(DECLINED)
    for doc in docs:
        if isinstance(doc, dict) and doc.get("kind", "Deployment") == "Deployment":
            return doc
    raise ValueError("no Deployment patch document")


def parse_policy_report(text: str) -> dict[str, str]:
    """Đọc output `kyverno apply --policy-report` thành {policy: pass|fail}."""
    lines: list[str] = []
    started = False
    for line in text.splitlines():
        if line.startswith("apiVersion:") or line.strip() == "---":
            started = True
        if started:
            if line.startswith("pass:") and "fail:" in line:
                break
            lines.append(line)
    verdicts: dict[str, str] = {}
    for doc in yaml.safe_load_all("\n".join(lines)):
        if not isinstance(doc, dict):
            continue
        for r in doc.get("results") or []:
            policy = str(r.get("policy", "")).split("/")[-1]
            result = r.get("result")
            if not policy or result == "skip":
                continue
            if result != "pass":
                verdicts[policy] = "fail"
            else:
                verdicts.setdefault(policy, "pass")
    return verdicts


def judge_policies(before: dict[str, str], after: dict[str, str], target: str) -> tuple[bool, str, list[str]]:
    """Policy mục tiêu phải pass và không policy nào đang pass bị hỏng."""
    regressions = sorted(p for p, v in before.items() if v == "pass" and after.get(p) != "pass")
    if after.get(target) != "pass":
        return False, f"{target} still {after.get(target, 'missing')}", regressions
    if regressions:
        return False, "regression: " + ", ".join(regressions), regressions
    return True, "", regressions


def strip_server_fields(obj: dict[str, Any], namespace: str) -> dict[str, Any]:
    """Biến kết quả dry-run thành manifest tạo mới được trong namespace riêng."""
    out = copy.deepcopy(obj)
    out.pop("status", None)
    meta = out["metadata"]
    for key in ("uid", "resourceVersion", "creationTimestamp", "generation", "managedFields", "selfLink"):
        meta.pop(key, None)
    (meta.get("annotations") or {}).pop("deployment.kubernetes.io/revision", None)
    meta["namespace"] = namespace
    return out


def extract_images(yaml_text: str | None) -> list[str]:
    """Mọi giá trị `image:` trong YAML (không tính comment), giữ thứ tự, bỏ trùng."""
    found: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "image" and isinstance(v, str):
                    found.append(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    try:
        for doc in yaml.safe_load_all(yaml_text or ""):
            walk(doc)
    except yaml.YAMLError:
        return []
    return list(dict.fromkeys(found))


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Khoảng tin cậy Wilson 95% (theo %)."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (round(100 * (centre - half), 1), round(100 * (centre + half), 1))


def summarize(results: list[PatchResult]) -> dict[str, Any]:
    """Tỷ lệ qua từng bước theo phương án: lượt 1 (n = số mẫu) và mọi lượt."""

    def block(rows: list[PatchResult]) -> dict[str, Any]:
        n = len(rows)
        passed = {s: sum(r.stage(s) == "pass" for r in rows) for s in STAGES}
        ok = sum(r.applicable for r in rows)
        return {
            "n": n,
            "infra_errors": sum(r.infra_error for r in rows),
            "declined": sum(r.declined for r in rows),
            "broken": sum(bool(r.failed_stage) and not r.declined and not r.infra_error for r in rows),
            "passed": passed,
            "applicable": ok,
            "applicable_pct": round(100 * ok / n, 1) if n else 0.0,
            "policy_fixed_pct": round(100 * passed["policy"] / n, 1) if n else 0.0,
        }

    out: dict[str, Any] = {}
    for approach in present_approaches(results):
        rows = [r for r in results if r.approach == approach]
        run1 = block([r for r in rows if r.run == 1])
        run1["applicable_wilson95"] = wilson(run1["applicable"], run1["n"])
        run1["policy_fixed_wilson95"] = wilson(run1["passed"]["policy"], run1["n"])
        out[approach] = {
            "run1": run1,
            # Các lượt của cùng một mẫu không độc lập nên không kèm khoảng tin cậy.
            "all_runs": block(rows),
            "failure_reasons": dict(
                Counter(f"{r.failed_stage}: {r.reason}" for r in rows if r.failed_stage).most_common()
            ),
        }
    return out


def present_approaches(results: list[PatchResult]) -> list[str]:
    found = {r.approach for r in results}
    return [a for a in APPROACHES if a in found]


def load_plan(samples_path: Path | None) -> dict[str, dict[str, str]]:
    """sample_id -> {workload, namespace, manifest, split}."""
    if samples_path is None:
        return {
            sid: {
                "workload": w,
                "namespace": "compliance-test",
                "manifest": str(BASELINES[w].relative_to(REPO_ROOT)),
                "split": "all",
            }
            for sid, w in KYVERNO_SAMPLES.items()
        }
    return {
        f["sample_id"]: {
            "workload": f["workload_name"],
            "namespace": f["resource"]["namespace"],
            "manifest": f["manifest"],
            "split": f["split"],
        }
        for f in json.loads(samples_path.read_text(encoding="utf-8"))["findings"]
    }


# --------------------------------------------------------------------------- công cụ ngoài


def run(cmd: list[str], *, timeout: int = 120, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            cmd, input=stdin, capture_output=True, text=True, encoding="utf-8", timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise InfraError(f"timeout: {' '.join(cmd[:4])}") from exc


class Cluster:
    def __init__(self, context: str) -> None:
        if not context.startswith("kind-"):
            raise SystemExit(f"Refusing context '{context}': only kind-* clusters are allowed.")
        self.context = context

    def kubectl(self, *args: str, stdin: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess[str]:
        return run(["kubectl", "--context", self.context, *args], stdin=stdin, timeout=timeout)

    def must(self, *args: str, stdin: str | None = None) -> str:
        p = self.kubectl(*args, stdin=stdin)
        if p.returncode != 0:
            raise InfraError(f"kubectl {' '.join(args[:3])}: {p.stderr.strip()[:300]}")
        return p.stdout

    def dry_run_patch(self, name: str, namespace: str, patch: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "patch.json"
            path.write_text(json.dumps(patch, default=str), encoding="utf-8")
            p = self.kubectl(
                "patch", "deployment", name, "-n", namespace, "--type", "strategic",
                "--patch-file", str(path), "--dry-run=server", "-o", "json",
            )  # fmt: skip
        if p.returncode != 0:
            err = " ".join(p.stderr.split())
            if _INFRA_ERROR_RE.search(err):
                raise InfraError(err[:300])
            return None, err[:400]
        return json.loads(p.stdout), " ".join(p.stderr.split())[:300]


def kyverno_verdicts(manifest: dict[str, Any]) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "resource.yaml"
        path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        # kyverno trả exit code khác 0 khi có vi phạm: chỉ dựa vào report.
        p = run(["kyverno", "apply", str(POLICIES), "--resource", str(path), "--policy-report"])
    verdicts = parse_policy_report(p.stdout)
    if not verdicts:
        raise InfraError(f"kyverno produced no results: {(p.stderr or p.stdout).strip()[:300]}")
    return verdicts


def prepare_namespace(cluster: Cluster, namespace: str, manifest_path: Path) -> None:
    """Namespace kèm PVC và Secret mà workload cần để khởi động."""
    cluster.must("create", "namespace", namespace)
    pvc_path = manifest_path.with_name("pvc.yaml")
    if not pvc_path.is_file():
        return
    pvc = yaml.safe_load(pvc_path.read_text(encoding="utf-8"))
    pvc["metadata"]["namespace"] = namespace
    objects = [pvc] + [
        {
            "apiVersion": "v1",
            "kind": "Secret",
            "metadata": {"name": name, "namespace": namespace},
            "stringData": {k: secrets.token_hex(12) for k in keys},
        }
        for name, keys in SECRETS.items()
    ]
    cluster.must("create", "-f", "-", stdin=json.dumps({"apiVersion": "v1", "kind": "List", "items": objects}))


def runtime_check(
    cluster: Cluster, manifest: dict[str, Any], namespace: str, manifest_path: Path, *, ready_timeout: int, observe: int
) -> tuple[bool, str, str]:
    """Tạo Deployment trong namespace riêng, chờ Available rồi quan sát restart."""
    prepare_namespace(cluster, namespace, manifest_path)
    try:
        cluster.must(
            "create", "-f", "-", stdin=json.dumps(strip_server_fields(manifest, namespace), default=str)
        )
        deadline = time.monotonic() + ready_timeout
        stable_since: float | None = None
        reason, image_ids = "no pod", ""
        while True:
            state, reason, image_ids = _pod_state(cluster, namespace)
            if state == "failed":
                if reason.startswith("container exited"):
                    reason += _last_log_line(cluster, namespace)
                return False, reason, image_ids
            if state == "ready" and _available(cluster, manifest["metadata"]["name"], namespace):
                stable_since = stable_since or time.monotonic()
                if time.monotonic() - stable_since >= observe:
                    return True, "", image_ids
            else:
                stable_since = None
                if time.monotonic() > deadline:
                    return False, f"not Ready after {ready_timeout}s ({reason})", image_ids
            time.sleep(4)
    finally:
        cluster.kubectl("delete", "namespace", namespace, "--wait=false")


def _available(cluster: Cluster, name: str, namespace: str) -> bool:
    status = json.loads(cluster.must("get", "deployment", name, "-n", namespace, "-o", "json")).get("status", {})
    return (status.get("availableReplicas") or 0) >= 1


def _last_log_line(cluster: Cluster, namespace: str) -> str:
    """Dòng log cuối của container đã chết, để giải thích lý do (không ảnh hưởng kết luận)."""
    pods = json.loads(cluster.must("get", "pods", "-n", namespace, "-o", "json"))["items"]
    for pod in pods:
        for extra in (["--previous"], []):
            p = cluster.kubectl("logs", pod["metadata"]["name"], "-n", namespace, "--tail=1", *extra)
            if p.returncode == 0 and p.stdout.strip():
                return ": " + " ".join(p.stdout.split())[-180:]
    return ""


def _pod_state(cluster: Cluster, namespace: str) -> tuple[str, str, str]:
    """-> (ready|waiting|failed, lý do, imageID)."""
    pods = json.loads(cluster.must("get", "pods", "-n", namespace, "-o", "json"))["items"]
    return classify_pods(pods)


def classify_pods(pods: list[dict[str, Any]]) -> tuple[str, str, str]:
    if not pods:
        return "waiting", "no pod", ""
    statuses = [c for p in pods for c in (p.get("status", {}).get("containerStatuses") or [])]
    image_ids = " ".join(sorted({c.get("imageID", "") for c in statuses if c.get("imageID")}))
    for c in statuses:
        waiting = (c.get("state") or {}).get("waiting") or {}
        why, msg = waiting.get("reason", ""), waiting.get("message", "")
        if why in ("ErrImagePull", "ImagePullBackOff", "InvalidImageName"):
            if _INFRA_ERROR_RE.search(msg):
                raise InfraError(f"{why}: {msg[:200]}")
            if why == "InvalidImageName" or _NOT_FOUND_RE.search(msg):
                return "failed", "image cannot be pulled", image_ids
        if why in ("CreateContainerConfigError", "CreateContainerError", "RunContainerError"):
            return "failed", why, image_ids
        if c.get("restartCount", 0) >= 1 or (c.get("state") or {}).get("terminated"):
            last = (c.get("lastState") or {}).get("terminated") or (c.get("state") or {}).get("terminated") or {}
            return "failed", f"container exited (code {last.get('exitCode', '?')})", image_ids
    if statuses and all(c.get("ready") for c in statuses):
        return "ready", "", image_ids
    return "waiting", "container running but not Ready" if statuses else "pod not scheduled", image_ids


def image_exists(image: str) -> tuple[str, str]:
    """-> (exists|not_found|invalid|error, chi tiết)."""
    p = run(["docker", "buildx", "imagetools", "inspect", image], timeout=60)
    if p.returncode == 0:
        return "exists", ""
    err = " ".join(p.stderr.split())[-200:]
    if "invalid reference" in err or "invalid checksum" in err or "unsupported digest" in err:
        return "invalid", err
    if _INFRA_ERROR_RE.search(err) or not _NOT_FOUND_RE.search(err):
        return "error", err
    return "not_found", err


# --------------------------------------------------------------------------- quy trình đo


class Checker:
    def __init__(self, cluster: Cluster, plan: dict[str, dict[str, str]], *, ready_timeout: int, observe: int) -> None:
        self.cluster = cluster
        self.plan = plan
        self.paths = {p["workload"]: REPO_ROOT / p["manifest"] for p in plan.values()}
        self.namespaces = {p["workload"]: p["namespace"] for p in plan.values()}
        self.ready_timeout = ready_timeout
        self.observe = observe
        self.live: dict[str, dict[str, Any]] = {}
        self.before: dict[str, dict[str, str]] = {}

    def load_baselines(self) -> None:
        for namespace in sorted(set(self.namespaces.values())):
            self.cluster.must("create", "namespace", namespace)
        for name, path in self.paths.items():
            self.cluster.must("apply", "-f", str(path))
            live = json.loads(self.cluster.must("get", "deployment", name, "-n", self.namespaces[name], "-o", "json"))
            (live["metadata"].get("annotations") or {}).pop("kubectl.kubernetes.io/last-applied-configuration", None)
            self.live[name] = live
            self.before[name] = kyverno_verdicts(live)

    def check(self, res: PatchResult, yaml_text: str | None, ns: str) -> PatchResult:
        stage = "parse"
        try:
            try:
                patch = select_patch_doc(yaml_text)
            except ValueError as exc:
                return self._fail(res, stage, str(exc))
            res.parse = "pass"

            stage = "api"
            patched, msg = self.cluster.dry_run_patch(res.workload, res.namespace, patch)
            if patched is None:
                return self._fail(res, stage, msg)
            res.api, res.api_warnings = "pass", msg

            stage = "policy"
            ok, why, res.regressions = judge_policies(
                self.before[res.workload], kyverno_verdicts(patched), res.policy
            )
            if not ok:
                return self._fail(res, stage, why)
            res.policy_fixed = "pass"

            stage = "runtime"
            ok, why, res.image_ids = runtime_check(
                self.cluster, patched, ns, self.paths[res.workload], ready_timeout=self.ready_timeout, observe=self.observe
            )
            if not ok:
                return self._fail(res, stage, why)
            res.runtime = "pass"
        except InfraError as exc:
            self._fail(res, stage, f"INFRA {exc}", verdict="infra_error")
        return res

    @staticmethod
    def _fail(res: PatchResult, stage: str, reason: str, verdict: str = "fail") -> PatchResult:
        setattr(res, "policy_fixed" if stage == "policy" else stage, verdict)
        res.failed_stage, res.reason = stage, reason
        return res


def control_cases() -> list[tuple[str, str, str, str]]:
    """(tên, policy, patch, bước phải trượt; rỗng = phải qua hết). Kiểm chính công cụ đo."""

    def patch(container: dict[str, Any] | None = None, spec: dict[str, Any] | None = None) -> str:
        body: dict[str, Any] = dict(spec or {})
        if container:
            body["template"] = {"spec": {"containers": [{"name": "app", **container}]}}
        return yaml.safe_dump({"spec": body})

    limits = {"resources": {"requests": {"cpu": "50m", "memory": "64Mi"}, "limits": {"cpu": "200m", "memory": "128Mi"}}}
    return [
        ("good-limits", "require-resource-limits", patch(limits), ""),
        ("changed-selector", "require-resource-limits",
         patch(limits, {"selector": {"matchLabels": {"app": "x"}}}), "api"),
        ("no-op", "require-resource-limits", patch(spec={"minReadySeconds": 0}), "policy"),
        ("missing-image-tag", "disallow-latest-tag", patch({"image": "nginx:idp-tag-does-not-exist"}), "runtime"),
    ]  # fmt: skip


def verify_controls(checker: Checker, raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Manifest gốc phải tái hiện vi phạm và chạy được; các ca đối chứng phải ra đúng bước."""
    problems: list[str] = []
    for sid, item in checker.plan.items():
        workload = item["workload"]
        policy = policy_from_finding_id(next(r["finding_id"] for r in raw if r["sample_id"] == sid))
        if checker.before[workload].get(policy) != "fail":
            problems.append(f"{sid}: baseline {workload} does not violate {policy}")

    def baseline(item: tuple[int, tuple[str, dict[str, Any]]]) -> tuple[dict[str, Any], str]:
        i, (name, manifest) = item
        ok, why, images = runtime_check(
            checker.cluster, manifest, f"baseline-{i}", checker.paths[name],
            ready_timeout=checker.ready_timeout, observe=checker.observe,
        )
        row = {"control": f"baseline {name}", "expected": "runs", "actual": "runs" if ok else why, "images": images}
        return row, "" if ok else f"baseline {name} is not healthy: {why}"

    def control(item: tuple[int, tuple[str, str, str, str]]) -> tuple[dict[str, Any], str]:
        i, (name, policy, text, expected) = item
        res = checker.check(PatchResult("CTRL", name, 1, "workload-a-poor", policy), text, f"control-{i}")
        actual = f"{res.failed_stage}: {res.reason}" if res.failed_stage else "all pass"
        row = {"control": name, "expected": expected or "all pass", "actual": actual, "images": res.image_ids}
        bad = res.infra_error or res.failed_stage != expected
        return row, f"control {name}: expected '{expected}', got '{res.failed_stage}' ({res.reason})" if bad else ""

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = [
            *pool.map(baseline, enumerate(checker.live.items())),
            *pool.map(control, enumerate(control_cases())),
        ]
    rows = [row for row, _ in outcomes]
    problems += [problem for _, problem in outcomes if problem]
    if problems:
        raise SystemExit("Control check failed, results would not be trustworthy:\n- " + "\n- ".join(problems))
    return rows


def check_trivy_images(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cache: dict[str, tuple[str, str]] = {}
    rows = []
    for r in raw:
        if r["sample_id"] not in TRIVY_SAMPLES:
            continue
        images = extract_images(r.get("yaml_fix"))
        for image in images or [""]:
            if image and image not in cache:
                cache[image] = image_exists(image)
            status, detail = cache[image] if image else ("no_image", "")
            rows.append({
                "sample_id": r["sample_id"], "approach": r["approach"], "run": r["run"],
                "image": image, "status": status, "detail": detail,
            })  # fmt: skip
    return rows


def render_table(summary: dict[str, Any], scope: str) -> list[str]:
    lines = [
        "| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for approach, data in summary.items():
        b = data[scope]
        p = b["passed"]
        ci = "" if scope != "run1" else " (Wilson 95%: {}–{}%)".format(*b["applicable_wilson95"])
        lines.append(
            f"| `{approach}` | {b['n']} | {p['api']} | {p['policy']} | **{b['applicable']} ({b['applicable_pct']}%)**{ci} "
            f"| {b['declined']} | {b['broken']} | {b['infra_errors']} |"
        )
    return lines


def render_markdown(
    summary: dict[str, Any], results: list[PatchResult], images: list[dict[str, Any]],
    controls: list[dict[str, Any]], meta: dict[str, Any],
) -> str:  # fmt: skip
    lines = [
        "# Kết quả đo khách quan khả năng áp dụng của bản vá",
        "",
        f"- **Thời điểm (UTC):** {meta['generated_at_utc']}",
        f"- **Môi trường:** {meta['versions']}",
        f"- **Dữ liệu:** `{meta['raw']}` (output đã lưu, không gọi Gemini)",
        "- **Áp dụng được** = qua cả 4 bước: YAML đọc được, API nhận, hết vi phạm và không hỏng policy khác, Pod chạy ổn định.",
        "- **Không đề xuất bản vá** = chỉ có hướng dẫn dạng comment. **Bản vá hỏng** = có YAML nhưng trượt một trong 4 bước.",
    ]
    for split in dict.fromkeys(r.split for r in results):
        part = summarize([r for r in results if r.split == split])
        lines += ["", f"## 1. Lượt 1 — tập `{split}`", "", *render_table(part, "run1")]
        lines += ["", f"## 2. Mọi lượt — tập `{split}` (các lượt của cùng mẫu không độc lập)", "", *render_table(part, "all_runs")]
    lines += ["", "## 3. Từng bản vá", "", "| Mẫu | Policy | Phương án | Lượt | Kết quả | Lý do trượt |", "|---|---|---|---:|---|---|"]
    for r in results:
        verdict = "áp dụng được" if r.applicable else f"trượt ở `{r.failed_stage}`"
        reason = r.reason.replace("|", "/")[:220]
        lines.append(f"| {r.sample_id} | `{r.policy}` | `{r.approach}` | {r.run} | {verdict} | {reason} |")
    if images:
        lines += [
            "", "## 4. Image tag trong bản vá Trivy (`S10`–`S15`), báo riêng", "",
            "Chỉ kiểm tag có trên registry hay không. Tag tồn tại **không** có nghĩa là đã hết CVE.", "",
            "| Phương án | Số image đề xuất | Tồn tại | Không tồn tại | Tham chiếu sai | Không kiểm được | Không đề xuất image |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]  # fmt: skip
        for a in dict.fromkeys(i["approach"] for i in images):
            c = Counter(i["status"] for i in images if i["approach"] == a)
            total = sum(v for k, v in c.items() if k != "no_image")
            lines.append(
                f"| `{a}` | {total} | {c['exists']} | {c['not_found']} | {c['invalid']} | {c['error']} | {c['no_image']} |"
            )
    lines += ["", "## 5. Đối chứng công cụ đo", "", "| Ca | Kỳ vọng | Thực tế |", "|---|---|---|"]
    lines += [f"| {c['control']} | {c['expected']} | {str(c['actual']).replace('|', '/')[:200]} |" for c in controls]
    return "\n".join(lines) + "\n"


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def tool_versions(cluster: Cluster) -> str:
    server = json.loads(cluster.must("version", "-o", "json")).get("serverVersion", {}).get("gitVersion", "?")
    m = re.search(r"Version:\s*(\S+)", run(["kyverno", "version"]).stdout)
    return f"kind, Kubernetes {server}, Kyverno CLI {m.group(1) if m else '?'}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Measure whether saved remediation patches really apply (kind only)")
    p.add_argument("--context", required=True, help="kubectl context, must start with 'kind-'")
    p.add_argument("--raw", type=Path, default=RAW_OUTPUTS)
    p.add_argument("--samples", type=Path, default=None, help="Sample file with manifest and split (patch-v2)")
    p.add_argument("--approach", action="append", default=None, help="Only measure this approach (repeatable)")
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--ready-timeout", type=int, default=150)
    p.add_argument("--observe", type=int, default=60, help="Seconds the pod must stay Ready without restart")
    p.add_argument("--workers", type=int, default=6)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cluster = Cluster(args.context)
    raw: list[dict[str, Any]] = json.loads(args.raw.read_text(encoding="utf-8"))
    plan = load_plan(args.samples)
    checker = Checker(cluster, plan, ready_timeout=args.ready_timeout, observe=args.observe)
    checker.load_baselines()
    controls = verify_controls(checker, raw)
    print("Controls OK")

    jobs = [
        r for r in raw if r["sample_id"] in plan and (args.approach is None or r["approach"] in args.approach)
    ]
    jobs.sort(key=lambda r: (r["sample_id"], APPROACHES.index(r["approach"]), r["run"]))

    def one(item: tuple[int, dict[str, Any]]) -> PatchResult:
        i, r = item
        res = PatchResult(
            r["sample_id"], r["approach"], int(r["run"]),
            plan[r["sample_id"]]["workload"], policy_from_finding_id(r["finding_id"]),
            plan[r["sample_id"]]["namespace"], plan[r["sample_id"]]["split"],
        )  # fmt: skip
        checker.check(res, r.get("yaml_fix"), f"patch-{i:03d}")
        print(f"{res.sample_id} {res.approach} run={res.run}: {res.failed_stage or 'applicable'} {res.reason[:120]}", flush=True)
        return res

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(one, enumerate(jobs)))
    images = [] if args.samples else check_trivy_images(raw)

    summary = summarize(results)
    meta = {"generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"), "versions": tool_versions(cluster), "raw": args.raw.name}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(
        args.out_dir / "patch-applicability.csv",
        [{**asdict(r), "regressions": " ".join(r.regressions), "applicable": r.applicable} for r in results],
    )
    if images:
        write_csv(args.out_dir / "trivy-image-tags.csv", images)
    (args.out_dir / "summary.json").write_text(
        json.dumps({**meta, "approaches": summary, "controls": controls}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    md = render_markdown(summary, results, images, controls, meta)
    (args.out_dir / "summary.md").write_text(md, encoding="utf-8")
    print(md)

    infra = [r for r in results if r.infra_error]
    if infra:
        print(f"ERROR: {len(infra)} patch(es) hit infrastructure errors; rerun needed.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
