#!/usr/bin/env python3
"""
Fake Argo CD HTTP API server cho CI E2E (scripts/backstage-e2e.sh, PR 3).
Chỉ dùng thư viện chuẩn Python; yêu cầu Authorization: Bearer <ARGOCD_TOKEN>
cho mọi route /api/v1/* (giống account `backstage` read-only trên EKS).
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HOST = os.environ.get("FAKE_ARGOCD_HOST", "0.0.0.0")
PORT = int(os.environ.get("FAKE_ARGOCD_PORT", "18080"))
EXPECTED_TOKEN = os.environ.get("FAKE_ARGOCD_TOKEN", "ci-dummy-argocd-token")

REPO_URL = "https://github.com/tranduyloc895/idp-compliance-scorecard.git"
REVISION = "dea4347000000000000000000000000000000000"
DEPLOYED_AT = "2026-12-23T06:00:00Z"


def make_app(service: str) -> dict:
    app_name = f"retail-store-{service}"
    source = {
        "repoURL": REPO_URL,
        "path": f"idp-gitops/apps/{service}",
        "targetRevision": "main",
    }
    return {
        "metadata": {
            "name": app_name,
            "namespace": "argocd",
            "uid": f"uid-{app_name}",
            "creationTimestamp": DEPLOYED_AT,
        },
        "spec": {
            "project": "default",
            "source": source,
            "destination": {
                "server": "https://kubernetes.default.svc",
                "namespace": "retail-store",
            },
            "syncPolicy": {
                "automated": {"prune": True, "selfHeal": True},
            },
        },
        "status": {
            "sync": {
                "status": "Synced",
                "revision": REVISION,
                "comparedTo": {
                    "source": source,
                    "destination": {
                        "server": "https://kubernetes.default.svc",
                        "namespace": "retail-store",
                    },
                },
            },
            "health": {
                "status": "Healthy",
            },
            "operationState": {
                "phase": "Succeeded",
                "message": "successfully synced (all tasks run)",
                "startedAt": DEPLOYED_AT,
                "finishedAt": DEPLOYED_AT,
                "syncResult": {
                    "revision": REVISION,
                    "source": source,
                },
            },
            "history": [
                {
                    "id": 1,
                    "revision": REVISION,
                    "deployedAt": DEPLOYED_AT,
                    "source": source,
                }
            ],
            "resources": [
                {
                    "group": "apps",
                    "version": "v1",
                    "kind": "Deployment",
                    "namespace": "retail-store",
                    "name": service,
                    "status": "Synced",
                    "health": {"status": "Healthy"},
                },
                {
                    "version": "v1",
                    "kind": "Service",
                    "namespace": "retail-store",
                    "name": service,
                    "status": "Synced",
                    "health": {"status": "Healthy"},
                },
            ],
        },
    }


APPS = {f"retail-store-{svc}": make_app(svc) for svc in ("ui", "cart", "catalog", "checkout", "orders")}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[fake-argocd] {self.address_string()} - {fmt % args}\n")

    def _send_json(self, code: int, payload: object) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/healthz":
            self._send_json(200, {"status": "ok"})
            return

        auth = self.headers.get("Authorization", "")
        if auth != f"Bearer {EXPECTED_TOKEN}":
            self._send_json(401, {"error": "unauthorized"})
            return

        if path == "/api/v1/applications":
            name = (qs.get("name") or [None])[0]
            if name:
                items = [APPS[name]] if name in APPS else []
            else:
                items = list(APPS.values())
            self._send_json(200, {"items": items})
            return

        if path.startswith("/api/v1/applications/"):
            parts = path[len("/api/v1/applications/") :].strip("/").split("/")
            app_name = parts[0]
            if app_name not in APPS:
                self._send_json(404, {"error": f"application {app_name} not found"})
                return
            if len(parts) == 1:
                self._send_json(200, APPS[app_name])
                return
            if len(parts) == 4 and parts[1] == "revisions" and parts[3] == "metadata":
                self._send_json(
                    200,
                    {
                        "author": "tranduyloc895",
                        "date": DEPLOYED_AT,
                        "message": f"ci: sync {app_name} fixture",
                    },
                )
                return

        self._send_json(404, {"error": f"not found: {path}"})


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    sys.stderr.write(f"[fake-argocd] listening on http://{HOST}:{PORT} ({len(APPS)} apps)\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

