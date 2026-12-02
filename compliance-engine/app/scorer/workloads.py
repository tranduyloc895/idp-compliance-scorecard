"""
Quy resource về workload sở hữu nó (audit 5.3).

Kyverno báo cùng một check trên Deployment (rule `autogen-*`), ReplicaSet và
Pod; Trivy Operator gắn VulnerabilityReport với ReplicaSet. Để chấm điểm theo
workload (A/B/C), mọi resource được quy về controller cấp cao nhất bằng quy
ước đặt tên của Kubernetes — report không mang ownerReferences:

  ReplicaSet <deploy>-<pod-template-hash>          → Deployment <deploy>
  Pod        <deploy>-<pod-template-hash>-<5 ký tự> → Deployment <deploy>
  Job        <cronjob>-<số phút>                   → CronJob <cronjob>
  Pod        <cronjob>-<số phút>-<5 ký tự>         → CronJob <cronjob>
  Pod        <statefulset>-<số thứ tự>             → StatefulSet <statefulset>

pod-template-hash và hậu tố Pod dùng bảng ký tự "an toàn" của Kubernetes
(không nguyên âm, không 0/1/3), nên tên thường như `my-backend` không bị nhầm.
Pod của DaemonSet / Pod trần giữ nguyên (không phân biệt được bằng tên).
"""

from __future__ import annotations

import re

# k8s.io/apimachinery/pkg/util/rand: SafeEncodeString alphabet
_SAFE = "bcdfghjklmnpqrstvwxz2456789"

_RS = re.compile(rf"^(?P<base>.+)-[{_SAFE}]{{6,10}}$")
_DEPLOY_POD = re.compile(rf"^(?P<base>.+)-[{_SAFE}]{{6,10}}-[{_SAFE}]{{5}}$")
_CRON_JOB = re.compile(r"^(?P<base>.+)-\d{8,}$")
_CRON_POD = re.compile(rf"^(?P<base>.+)-\d{{8,}}-[{_SAFE}]{{5}}$")
_STS_POD = re.compile(r"^(?P<base>.+)-\d+$")

# Kind không phải workload (không chấm điểm theo workload)
NON_WORKLOAD_KINDS = {"Node", "Namespace", "Cluster", "ClusterRole", "ClusterRoleBinding"}


def resolve_workload(kind: str, name: str) -> tuple[str, str]:
    """(kind, name) của workload sở hữu resource; trả nguyên nếu không quy được."""
    if kind == "ReplicaSet":
        m = _RS.match(name)
        if m:
            return "Deployment", m["base"]
    elif kind == "Job":
        m = _CRON_JOB.match(name)
        if m:
            return "CronJob", m["base"]
    elif kind == "Pod":
        for pattern, owner in ((_CRON_POD, "CronJob"), (_DEPLOY_POD, "Deployment"), (_STS_POD, "StatefulSet")):
            m = pattern.match(name)
            if m:
                return owner, m["base"]
    return kind, name


def workload_of(kind: str, name: str, namespace: str | None) -> tuple[str, str] | None:
    """Workload của resource namespaced; None cho resource cluster-scoped."""
    if not namespace or kind in NON_WORKLOAD_KINDS:
        return None
    return resolve_workload(kind, name)
