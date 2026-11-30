#!/usr/bin/env python3
"""Tổng CPU/memory request của manifest đã render (k8s-render-check.sh gọi).

    python3 scripts/resource-requests.py <nodes> <alloc_cpu_m_per_node> <file.yaml>...

Tính theo namespace: Deployment/StatefulSet x replicas, DaemonSet x số node,
Prometheus/Alertmanager CR (operator tạo StatefulSet). Job/CronJob in riêng vì
chỉ chạy tạm thời. Cộng ước tính phần kube-system không nằm trong render
(addon EKS). Lab 2026-11-16: 2x t3.large thiếu CPU request dù CPU dùng thật
8-38% -> script này cho thấy trước khi lên cluster.

Exit 1 nếu tổng request thường trực vượt BUDGET (mặc định 85%) allocatable.
"""
import os
import sys
from collections import defaultdict

import yaml

# Addon EKS không có trong render (ước tính từ manifest mặc định của addon):
# kube-proxy 100m + aws-node 25m + ebs-csi-node ~30m mỗi node; coredns 2x100m;
# ebs-csi-controller 2 replica ~60m.
SYSTEM_PER_NODE_M = 155
SYSTEM_FIXED_M = 320
BUDGET = float(os.environ.get("REQUEST_BUDGET", "0.85"))

POD_KINDS = {"Deployment": "replicas", "StatefulSet": "replicas", "ReplicaSet": "replicas"}


def cpu_m(v):
    if v is None:
        return 0
    s = str(v)
    return int(float(s[:-1])) if s.endswith("m") else int(float(s) * 1000)


def mem_mi(v):
    if v is None:
        return 0
    s = str(v)
    to_bytes = {"Ki": 2**10, "Mi": 2**20, "Gi": 2**30, "K": 10**3, "M": 10**6, "G": 10**9}
    for u in ("Ki", "Mi", "Gi", "K", "M", "G"):  # hậu tố 2 ký tự trước
        if s.endswith(u):
            return float(s[: -len(u)]) * to_bytes[u] / 2**20
    return float(s) / 2**20


def pod_requests(pod_spec):
    def total(containers):
        c = m = 0
        for ct in containers or []:
            req = ((ct.get("resources") or {}).get("requests")) or {}
            c += cpu_m(req.get("cpu"))
            m += mem_mi(req.get("memory"))
        return c, m

    c, m = total(pod_spec.get("containers"))
    ic, im = total(pod_spec.get("initContainers"))  # init chạy tuần tự: lấy max
    return max(c, ic), max(m, im)


def main():
    nodes = int(sys.argv[1])
    alloc_m = int(sys.argv[2])
    rows = defaultdict(lambda: [0, 0.0, []])  # ns -> cpu, mem, [items]
    transient = []
    docs = []
    hpa_min = {}  # (kind, name) -> minReplicas
    for f in sys.argv[3:]:
        # helm template không có --namespace -> metadata.namespace=default; chart
        # upstream gom theo tên release (file) cho dễ đọc.
        upstream = os.sep + "upstream" + os.sep in os.path.normpath(f)
        for doc in yaml.safe_load_all(open(f, encoding="utf-8")):
            if not isinstance(doc, dict):
                continue
            docs.append((f, upstream, doc))
            if doc.get("kind") == "HorizontalPodAutoscaler":
                spec = doc.get("spec") or {}
                ref = spec.get("scaleTargetRef") or {}
                hpa_min[(ref.get("kind"), ref.get("name"))] = spec.get("minReplicas", 1) or 1
    for f, upstream, doc in docs:
        kind = doc.get("kind")
        meta = doc.get("metadata") or {}
        release = os.path.basename(f).rsplit(".", 1)[0]
        ns = release if upstream else (meta.get("namespace") or release)
        spec = doc.get("spec") or {}
        if kind in POD_KINDS:
            n = spec.get("replicas")
            n = 1 if n is None else n  # Kubernetes mặc định 1 (vd chart kyverno để null)
            n = max(n, hpa_min.get((kind, meta.get("name")), 0))
            c, m = pod_requests(((spec.get("template") or {}).get("spec")) or {})
        elif kind == "DaemonSet":
            n = nodes
            c, m = pod_requests(((spec.get("template") or {}).get("spec")) or {})
        elif kind in ("Prometheus", "Alertmanager"):
            n = spec.get("replicas", 1) or 1
            req = ((spec.get("resources") or {}).get("requests")) or {}
            c, m = cpu_m(req.get("cpu")), mem_mi(req.get("memory"))
        elif kind in ("Job", "CronJob"):
            tpl = spec.get("jobTemplate", {}).get("spec", spec) if kind == "CronJob" else spec
            c, m = pod_requests(((tpl.get("template") or {}).get("spec")) or {})
            transient.append((ns, f"{kind}/{meta.get('name')}", c, m))
            continue
        else:
            continue
        rows[ns][0] += c * n
        rows[ns][1] += m * n
        rows[ns][2].append((f"{kind}/{meta.get('name')}", n, c, m))

    total_c = sum(r[0] for r in rows.values()) + SYSTEM_PER_NODE_M * nodes + SYSTEM_FIXED_M
    total_m = sum(r[1] for r in rows.values())
    cap = alloc_m * nodes
    print(f"{'namespace':<16}{'cpu req':>10}{'mem req':>10}")
    for ns, (c, m, items) in sorted(rows.items(), key=lambda kv: -kv[1][0]):
        print(f"{ns:<16}{c:>9}m{m:>8.0f}Mi")
        for name, n, ic, im in sorted(items, key=lambda x: -x[2] * x[1]):
            if ic:
                print(f"    {name:<52} x{n} {ic}m {im:.0f}Mi")
    print(f"{'kube-system*':<16}{SYSTEM_PER_NODE_M * nodes + SYSTEM_FIXED_M:>9}m   (*ước tính addon EKS)")
    print(f"TOTAL {total_c}m CPU, {total_m:.0f}Mi mem (chưa gồm kube-system) / allocatable {cap}m "
          f"({nodes} node x {alloc_m}m) = {total_c / cap:.0%}; budget {BUDGET:.0%}")
    if transient:
        peak = max(t[2] for t in transient)
        print(f"Job/CronJob (tạm thời, lớn nhất {peak}m): " + ", ".join(f"{t[1]} {t[2]}m" for t in transient))
    if total_c > cap * BUDGET:
        print("FAIL: tổng CPU request vượt budget — pod sẽ Pending (Insufficient cpu) nếu autoscaler không thêm node")
        sys.exit(1)


if __name__ == "__main__":
    main()
