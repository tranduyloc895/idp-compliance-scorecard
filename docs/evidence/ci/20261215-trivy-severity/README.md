# Evidence điều tra Q1 — Trivy `UNKNOWN` severity (2026-12-15)

## Các GitHub Actions runs tham chiếu
- `validate` (2026-12-10, Trivy `v0.70.0` trên `nginx:latest`): run [`48491547080`](https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/48491547080), job `148963403478` (`experiment-images (workload-a-poor)`) — 2 HIGH + 5 MEDIUM (13 findings, 7 CVEs).
- `validate` (2026-12-15, Trivy `v0.70.0` trên `nginx:latest`): run [`49481613124`](https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/49481613124), job `152326224116` (`experiment-images (workload-a-poor)`) — cùng 2 HIGH + 5 MEDIUM (13 findings, 7 CVEs).
- `diag-trivy-severity` (2026-12-15, so sánh Trivy `0.70.0` vs `0.76.1` trên đúng digest lab 2026-12-10 với cùng DB): run [`49484753304`](https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/49484753304), jobs `152336623475` (`scan`) và `152336623175` (`operator-config`).

## Files trong thư mục
- [`diag-summary.md`](diag-summary.md) — bảng đếm theo severity (A và C) và chi tiết 13 finding của A cho cả `0.70.0` và `0.76.1`.
- [`0.70.0-a-all.json`](0.70.0-a-all.json), [`0.70.0-a-filtered.json`](0.70.0-a-filtered.json), [`0.76.1-a-all.json`](0.76.1-a-all.json), [`0.76.1-a-filtered.json`](0.76.1-a-filtered.json) — JSON scan digest Workload A từ artifact `diag-trivy-out`.
- [`db-0761.json`](db-0761.json), [`0700-db-fallback.txt`](0700-db-fallback.txt) — metadata DB dùng chung (`UpdatedAt: 2026-12-15T01:13:46Z`).
- [`operator-config.md`](operator-config.md) — `helm template` chart `trivy-operator` `0.38.1` (`mirror.gcr.io/aquasec/trivy-operator:0.36.1`, `trivy.tag: "0.76.1"`).
- [`trivy-operator-v0.36.1-io-excerpt.go`](trivy-operator-v0.36.1-io-excerpt.go) — trích `pkg/vulnerabilityreport/io.go#L131-L269` từ [`aquasecurity/trivy-operator@v0.36.1`](https://github.com/aquasecurity/trivy-operator/blob/v0.36.1/pkg/vulnerabilityreport/io.go#L131-L269).
