# ${{ values.serviceName }}

${{ values.description }}

Scaffolded via Backstage Golden Path (`new-microservice`, Go 1.26 + distroless nonroot).

## Endpoints

- `GET /` — service status JSON
- `GET /health` — liveness & readiness probe
- `GET /metrics` — Prometheus metrics

## Deployment

- **CI:** `.github/workflows/ci-golden-path.yml` (creates ECR `golden/${{ values.serviceName }}`, builds & Trivy-scans `CRITICAL,HIGH`, updates `idp-gitops/golden/${{ values.serviceName }}/values.yaml`)
- **GitOps:** `idp-gitops/argocd/golden-${{ values.serviceName }}-application.yml` (namespace `golden-path`)
- **Compliance:** hardened by default (`runAsNonRoot`, `readOnlyRootFilesystem`, `drop: [ALL]`, probes, resource limits, standard labels)
