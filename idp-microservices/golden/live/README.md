# live

Golden Path live EKS verification service

Scaffolded via Backstage Golden Path (`new-microservice`, Go 1.26 + distroless nonroot).

## Endpoints

- `GET /` — service status JSON
- `GET /health` — liveness & readiness probe
- `GET /metrics` — Prometheus metrics

## Deployment

- **CI:** `.github/workflows/ci-golden-path.yml` (creates ECR `golden/live`, builds & Trivy-scans `CRITICAL,HIGH`, updates `idp-gitops/golden/live/values.yaml`)
- **GitOps:** `idp-gitops/argocd/golden-live-application.yml` (namespace `golden-path`)
- **Compliance:** hardened by default (`runAsNonRoot`, `readOnlyRootFilesystem`, `drop: [ALL]`, probes, resource limits, standard labels)
