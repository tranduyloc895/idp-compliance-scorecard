# demo-capture

Go microservice scaffolded via IDP Golden Path

Scaffolded via Backstage Golden Path (`new-microservice`, Go 1.26 + distroless nonroot).

## Endpoints

- `GET /` — service status JSON
- `GET /health` — liveness & readiness probe
- `GET /metrics` — Prometheus metrics

## Deployment

- **CI:** `.github/workflows/ci-golden-path.yml` (creates ECR `golden/demo-capture`, builds & Trivy-scans `CRITICAL,HIGH`, updates `idp-gitops/golden/demo-capture/values.yaml`)
- **GitOps:** `idp-gitops/argocd/golden-demo-capture-application.yml` (namespace `golden-path`)
- **Compliance:** hardened by default (`runAsNonRoot`, `readOnlyRootFilesystem`, `drop: [ALL]`, probes, resource limits, standard labels)
