# Bằng chứng Lab 7 — Hoàn tất IDP Core trên EKS + EC2 (2026-12-24)

**Thời điểm dựng:** `2026-12-24T04:15:31Z` (`aws-up.sh --with-backstage --yes`, xong + `smoke.sh` PASS lúc `04:57:46Z`, tổng **2535s = 42,2 phút**).  
**Evidence dựng:** `docs/evidence/aws/20261224T041531Z-up/`  
**Evidence huỷ:** `docs/evidence/aws/20261224T063535Z-down/`  
**Môi trường:** EKS 1.35 (`2× t3.large`), 24→25 Argo CD Applications (`Synced/Healthy`), Backstage EC2 `t3.medium` (`app-config.ec2.yaml` + `app-config.argocd.yaml`, port 7007 đóng trên SG, truy cập qua SSM tunnel `http://localhost:7007`), Gemini `gemini-3.5-flash-lite`.

## 1. Hồi quy A/B/C & Retail Store 5 services (so với Lab 6)

| Workload / Phạm vi | Lab 6 (2026-12-23) | Lab 7 (2026-12-24) | `valid` | `coverage` | Chênh lệch / Ghi chú |
|---|---|---|---|---|---|
| `workload-a-poor` | 31.15 (Poor) | **31.15** (Poor) | `true` | `1.0` | **0.00** (`nginx@sha256:d7651a0bea498cc758e97b83fd83bfd43971169f4a5ef8009ccda1cec48813e7`, 0 CVE) |
| `workload-b-excellent` | 100.0 (Excellent) | **100.0** (Excellent) | `true` | `1.0` | **0.00** (image tự build mới `af35719-4`, 0 CVE) |
| `workload-c-fair` | 40.64 (Poor) | **40.64** (Poor) | `true` | `1.0` | **0.00** (`nginxinc/nginx-unprivileged@sha256:f9dc6a4b...`, 179 CVE) |
| `infrastructure` (kube-bench) | 28.75 (Poor) | **28.75** (Poor) | `true` | `1.0` | **0.00** (16 kube-bench checks) |
| `retail-store/{ui,cart,catalog,checkout,orders}` | 16.41 (Poor) | **16.41** (Poor, cả 5/5) | `true` | `1.0` | **0.00** (chứng minh hardening `charts/microservice` ở PR #29 không làm lệch điểm Retail Store) |
| `golden-path/demo` (tạo ở Bước 5, PR #30) | — | **100.0** (Excellent) | `true` | `1.0` | `12 passed / 0 failed` (`WS=100, SC=100, PC=100`) |

File bằng chứng: `../20261224T041531Z-up/scores-abc.md`, `scores-cluster.json`, `scores-retail-store.json`, `scores-golden-path-initial.json`, `findings-demo.json`.

## 2. Xác minh Backstage EC2 qua SSM Tunnel (`http://localhost:7007`)

- **Tắt guest auth trên EC2 (quyết định D4):** `GET http://localhost:7007/api/auth/guest/refresh` trả **HTTP 403** (`ec2-tunnel-checks.json`).
- **Software Catalog trên EC2:** nạp đủ 5 Retail Store components + tự động phát hiện `demo` và `live` từ GitHub wildcard URL (`ec2-tunnel-checks.json`, `ec2-backstage-live-check.json`).
- **Plugin Argo CD (read-only account `backstage` qua internal LB `argocd-server-internal`):** trả **`Synced / Healthy`** cho cả 7 Application: `retail-store-{ui,cart,catalog,checkout,orders}`, `golden-demo`, và `golden-live`.
- **Proxy Compliance Engine (`backend.auth.externalAccess`):**
  - `/scores` (`21.6`, `valid=true`), `/scores/workloads?namespace=retail-store` (5/5 `16.41`), `/scores/workloads?namespace=golden-path` (`demo=100.0`, `live=100.0`).
  - `/ai/summary` (`ec2-proxy-ai-summary.json`, `gemini-3.5-flash-lite`, `latency_ms=2857.52`, `cost=$0.0027137`).
  - `/findings/16387/recommendation` (`SC-002`) & `/ai-recommendation?strategy=context_enriched` (`ec2-proxy-ui-ai-rec.json`, `latency_ms=1145.21`).
- **Ghi chú trung thực về ảnh chụp trình duyệt ở Lab 7:** Do Chrome DevTools MCP chưa kết nối được trong phiên và người dùng chọn không tự chụp ảnh thủ công trên EC2, ảnh chụp trình duyệt GitHub OAuth + CI/CD tab + Scaffolder `/create` được lưu từ Bước 5 (`docs/evidence/backstage/20261224T0247Z-golden-path-local/`), còn trên EC2 Lab 7 toàn bộ luồng OAuth/guest-403, Catalog, Argo CD plugin, Proxy, AI Summary & AI Recommendation được xác minh trực tiếp qua SSM tunnel (`http://localhost:7007`).

## 3. Service Golden Path thứ hai (`live`, PR #31) — Mốc giờ E2E trên EKS sống

Service `live` được render đúng nguyên bản từ `backstage/templates/new-microservice/skeleton/` (nhánh `golden/live`, PR #31, CI `validate` PASS 17/17 tại run `51516114013`):

| Giai đoạn | Mốc giờ (UTC) | Độ trễ từ Merge | Bằng chứng |
|---|---|---|---|
| Render skeleton & tạo nhánh `golden/live` | `2026-12-24T05:15:10Z` | — | `live-timeline.json` |
| Mở PR #31 (`feat(golden): onboard live`) | `2026-12-24T05:15:40Z` | — | https://github.com/tranduyloc895/idp-compliance-scorecard/pull/31 |
| CI `validate` PR #31 PASS (17/17, Kyverno 9/9) | `2026-12-24T05:22:51Z` | — | https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/51516114013 |
| **Merge PR #31 (`3420f89`)** | `2026-12-24T06:21:50Z` | `0s` | `live-timeline.json` |
| `CI — Golden Path` xong (tạo ECR `golden/live` 10s, build/Trivy 0 CVE `1m37s`, ghi tag `cd1e7f7` 6s) | `2026-12-24T06:24:09Z` | **+2m19s** | https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/51525864889 |
| Argo CD thấy app `golden-live` | `2026-12-24T06:24:52Z` | **+3m02s** | `live-timeline.json` |
| Argo CD `golden-live` **`Synced / Healthy`** (tag `3420f89`) | `2026-12-24T06:27:18Z` | **+5m28s** | `live-timeline.json` |
| Pod `live` **`Ready`** (`golden/live:3420f89`) | `2026-12-24T06:27:21Z` | **+5m31s** | `live-timeline.json` |
| Đủ Kyverno PolicyReport + Trivy VulnerabilityReport | `2026-12-24T06:27:39Z` | **+5m49s** | `live-timeline.json` |
| Compliance Engine chấm điểm (`scan 9`) | `2026-12-24T06:28:07Z` | **+6m17s** | **`100.0 Excellent`** (`valid=true`, `coverage=1.0`, `12/12 pass`), `scores-golden-path-live-initial.json` |
| Hiện trên Backstage EC2 (Catalog + Argo CD + Proxy) | `2026-12-24T06:28:08Z` | **+6m18s** | `ec2-backstage-live-check.json` |

**Kết quả mục tiêu:** `live` đạt **100.0 / 100 Excellent** (vượt mục tiêu ≥ 90), `valid=true`, `coverage=1.0`.

## 4. Vòng khắc phục 3.3.3 trên chính `live` (GitOps Remediation Loop)

| Bước | Commit / Scan | Điểm `live` | Phân loại | `WS` / `SC` / `PC` | Chi tiết & Bằng chứng |
|---|---|---|---|---|---|
| 1. Trạng thái ban đầu | `cd1e7f7` / `scan 9` | **100.00** | Excellent | `100 / 100 / 100` | `12 passed / 0 failed`, `valid=true`, `cov=1.0` (`scores-golden-path-live-initial.json`) |
| 2. Tắt `readOnlyRootFilesystem: false` | `c04e7ce` / `scan 10` | **86.54** (`−13.46`) | Good | `75 / 100 / 100` | Argo sync `06:29:14Z`, Kyverno FAIL `06:29:29Z` (`KYV-require-read-only-rootfs-3fbf6eb8`, `medium`, `11 pass / 1 fail`) (`loop-333-broken-scores.json`) |
| 3. Lấy khuyến nghị Rule + AI | finding DB `#31627` | — | — | — | Rule **`WS-003`** (`0.294 ms`, `loop-333-broken-rule-rec.json`); AI **`gemini-3.5-flash-lite`** (`1177.44 ms`, `urgency=soon`, `$0.0014218`, `loop-333-broken-ai-rec.json`); CSV export 5 dòng (`recommendations-export.csv`) |
| 4. Sửa lại `readOnlyRootFilesystem: true` | `33518a3` / `scan 12` | **100.00** (`+13.46`) | Excellent | `100 / 100 / 100` | Argo sync `06:31:03Z`, Engine & EC2 Proxy đều xác nhận `100.0` (`12 pass / 0 fail`, `valid=true`, `cov=1.0`), bỏ qua ReplicaSet cũ `live-6d9d7749df` (0 replica) (`loop-333-recovered-scores.json`) |

## 5. Số đo hệ thống 3.3.4 (Prometheus — cửa sổ 90 phút, uptime cụm ~115 phút)

Thu thập từ `kps-kube-prometheus-stack-prometheus` lúc `2026-12-24T06:31:16Z` (`prometheus-334-final.json`, `kubectl-top-nodes.txt`, `kubectl-get-pods-all.txt`):

### Tài nguyên Node (`2× t3.large`, mỗi node 2 vCPU / 7818.5 MiB RAM)

| Node | CPU hiện tại (Prom / `top`) | CPU TB 90m | CPU đỉnh 90m | RAM hiện tại (Prom / `top`) | RAM TB 90m | RAM đỉnh 90m |
|---|---|---|---|---|---|---|
| `ip-10-0-1-36` | 24.03% / 26% (`508m`) | **21.04%** | 28.48% | 3991 MiB (51.05%) / 4641 MiB (65%) | **49.93%** | 52.07% |
| `ip-10-0-2-106` | 22.35% / 11% (`214m`) | **14.64%** | 70.54% | 2236 MiB (28.60%) / 2526 MiB (35%) | **27.13%** | 31.15% |
| `ip-10-0-2-53` *(node phụ do CA scale tạm lúc khởi động)* | đã scale-in | 32.85% | 81.37% | đã scale-in | 8.60% | 8.62% |

### Uptime & Độ ổn định Pod (cửa sổ 90 phút)

- **Pod thường trực (loại trừ CronJob `compliance-scan-*`, Trivy scan Jobs, Kyverno migrate Job và pod rolling update của `live`):** **37/37 pod đạt 100.0% Ready** xuyên suốt 90 phút đo.
- **Thời gian hoạt động (uptime) theo namespace tại `06:31Z`:**
  - `argocd` (6 pods): 114.8–114.9 phút (**0 restart**)
  - `trivy-system` (1 pod): 113.9 phút (**0 restart**)
  - `kyverno` (3 pods): 113.0 phút (**0 restart**)
  - `retail-store` (9 pods): 108.6–113.9 phút (**0 restart**)
  - `monitoring` (11 pods): 106.6–111.1 phút (**0 restart**)
  - `golden-path` (`demo` 106.8 phút; `live` rolling update theo vòng 3.3.3): **0 restart**
  - `compliance` (engine + postgres + redis ~112.1 phút): **2 restart** (chờ Postgres khởi động lần đầu lúc bootstrap).

