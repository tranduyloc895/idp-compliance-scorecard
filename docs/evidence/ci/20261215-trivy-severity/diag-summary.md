# Diagnostic Run Summary — `diag-trivy-severity` (Run `49484753304`, 2026-12-15)

- **DB note (`0700-db-fallback.txt`):** 0.70.0 accepted shared DB
- **Shared DB (`db-0761.json`):** `{"Version":"0.76.1","VulnerabilityDB":{"Version":2,"NextUpdate":"2026-12-16T01:13:46.649904345Z","UpdatedAt":"2026-12-15T01:13:46.649904606Z","DownloadedAt":"2026-12-15T07:04:59.781502911Z"}}`
- **Workload A digest:** `docker.io/library/nginx@sha256:de707b1306d43065f013aa76e07e2730dc380dd813e45cfd4d36a3cd54fc195d`
- **Workload C digest:** `docker.io/nginxinc/nginx-unprivileged@sha256:f9dc6a4b27715a9cf0cecf0780c8b84df9a6eb31f18a67ba0d63e4f99cc5c8e9`

## Counts by Severity

| Artifact JSON | Counts |
|---|---|
| `0.70.0-a-all.json` | `{"HIGH": 3, "LOW": 6, "MEDIUM": 10, "UNKNOWN": 51}` |
| `0.70.0-a-filtered.json` | `{"HIGH": 3, "MEDIUM": 10}` |
| `0.70.0-c-all.json` | `{"CRITICAL": 9, "HIGH": 80, "LOW": 50, "MEDIUM": 90, "UNKNOWN": 12}` |
| `0.70.0-c-filtered.json` | `{"CRITICAL": 9, "HIGH": 80, "MEDIUM": 90}` |
| `0.76.1-a-all.json` | `{"HIGH": 3, "LOW": 6, "MEDIUM": 10, "UNKNOWN": 51}` |
| `0.76.1-a-filtered.json` | `{"HIGH": 3, "MEDIUM": 10}` |
| `0.76.1-c-all.json` | `{"CRITICAL": 9, "HIGH": 80, "LOW": 50, "MEDIUM": 90, "UNKNOWN": 12}` |
| `0.76.1-c-filtered.json` | `{"CRITICAL": 9, "HIGH": 80, "MEDIUM": 90}` |

## Workload A (`0.70.0`, `CRITICAL,HIGH,MEDIUM`, `ignoreUnfixed=true`)

| VulnerabilityID | PkgName | Severity | SeveritySource | VendorSeverity | CVSS (V3Score) | FixedVersion |
|---|---|---|---|---|---|---|
| CVE-2026-115819 | libc-bin | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 4.8}` | 2.41-12+deb13u6 |
| CVE-2026-115819 | libc6 | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 4.8}` | 2.41-12+deb13u6 |
| CVE-2026-121757 | libc-bin | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-121757 | libc6 | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-121758 | libc-bin | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-121758 | libc6 | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-124024 | libc-bin | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-124024 | libc6 | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-124851 | libzstd1 | HIGH | `` | `{"alma": 3, "amazon": 2, "azure": 3, "oracle-oval": 3, "redhat": 3, "rocky": 3, "ubuntu": 2}` | `{"redhat": 7.5}` | 1.5.7+dfsg-1+deb13u1 |
| CVE-2026-136270 | libc-bin | HIGH | `` | `{"alma": 3, "amazon": 3, "oracle-oval": 3, "redhat": 3, "rocky": 3, "ubuntu": 3}` | `{"redhat": 7.8}` | 2.41-12+deb13u6 |
| CVE-2026-136270 | libc6 | HIGH | `` | `{"alma": 3, "amazon": 3, "oracle-oval": 3, "redhat": 3, "rocky": 3, "ubuntu": 3}` | `{"redhat": 7.8}` | 2.41-12+deb13u6 |
| CVE-2026-84243 | libc-bin | MEDIUM | `` | `{"alma": 3, "amazon": 3, "oracle-oval": 3, "photon": 3, "redhat": 2, "rocky": 3, "ubuntu": 2}` | `{"redhat": 7}` | 2.41-12+deb13u6 |
| CVE-2026-84243 | libc6 | MEDIUM | `` | `{"alma": 3, "amazon": 3, "oracle-oval": 3, "photon": 3, "redhat": 2, "rocky": 3, "ubuntu": 2}` | `{"redhat": 7}` | 2.41-12+deb13u6 |

## Workload A (`0.76.1`, `CRITICAL,HIGH,MEDIUM`, `ignoreUnfixed=true`)

| VulnerabilityID | PkgName | Severity | SeveritySource | VendorSeverity | CVSS (V3Score) | FixedVersion |
|---|---|---|---|---|---|---|
| CVE-2026-115819 | libc-bin | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 4.8}` | 2.41-12+deb13u6 |
| CVE-2026-115819 | libc6 | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 4.8}` | 2.41-12+deb13u6 |
| CVE-2026-121757 | libc-bin | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-121757 | libc6 | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-121758 | libc-bin | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-121758 | libc6 | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-124024 | libc-bin | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-124024 | libc6 | MEDIUM | `` | `{"redhat": 2, "ubuntu": 2}` | `{"redhat": 5.9}` | 2.41-12+deb13u6 |
| CVE-2026-124851 | libzstd1 | HIGH | `` | `{"alma": 3, "amazon": 2, "azure": 3, "oracle-oval": 3, "redhat": 3, "rocky": 3, "ubuntu": 2}` | `{"redhat": 7.5}` | 1.5.7+dfsg-1+deb13u1 |
| CVE-2026-136270 | libc-bin | HIGH | `` | `{"alma": 3, "amazon": 3, "oracle-oval": 3, "redhat": 3, "rocky": 3, "ubuntu": 3}` | `{"redhat": 7.8}` | 2.41-12+deb13u6 |
| CVE-2026-136270 | libc6 | HIGH | `` | `{"alma": 3, "amazon": 3, "oracle-oval": 3, "redhat": 3, "rocky": 3, "ubuntu": 3}` | `{"redhat": 7.8}` | 2.41-12+deb13u6 |
| CVE-2026-84243 | libc-bin | MEDIUM | `` | `{"alma": 3, "amazon": 3, "oracle-oval": 3, "photon": 3, "redhat": 2, "rocky": 3, "ubuntu": 2}` | `{"redhat": 7}` | 2.41-12+deb13u6 |
| CVE-2026-84243 | libc6 | MEDIUM | `` | `{"alma": 3, "amazon": 3, "oracle-oval": 3, "photon": 3, "redhat": 2, "rocky": 3, "ubuntu": 2}` | `{"redhat": 7}` | 2.41-12+deb13u6 |
