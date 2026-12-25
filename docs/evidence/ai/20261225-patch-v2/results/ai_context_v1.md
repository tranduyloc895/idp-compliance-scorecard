# Kết quả đo khách quan khả năng áp dụng của bản vá

- **Thời điểm (UTC):** 2026-12-25T03:46:06+00:00
- **Môi trường:** kind, Kubernetes v1.35.8, Kyverno CLI 1.19.2
- **Dữ liệu:** `raw_outputs.json` (output đã lưu, không gọi Gemini)
- **Áp dụng được** = qua cả 4 bước: YAML đọc được, API nhận, hết vi phạm và không hỏng policy khác, Pod chạy ổn định.
- **Không đề xuất bản vá** = chỉ có hướng dẫn dạng comment. **Bản vá hỏng** = có YAML nhưng trượt một trong 4 bước.

## 1. Lượt 1 — tập `held_out`

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ai_context_v1` | 25 | 17 | 16 | **12 (48.0%)** (Wilson 95%: 30.0–66.5%) | 0 | 13 | 0 |

## 2. Mọi lượt — tập `held_out` (các lượt của cùng mẫu không độc lập)

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ai_context_v1` | 75 | 54 | 50 | **36 (48.0%)** | 0 | 39 | 0 |

## 1. Lượt 1 — tập `tuned`

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ai_context_v1` | 9 | 6 | 6 | **3 (33.3%)** (Wilson 95%: 12.1–64.6%) | 0 | 6 | 0 |

## 2. Mọi lượt — tập `tuned` (các lượt của cùng mẫu không độc lập)

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ai_context_v1` | 27 | 20 | 20 | **9 (33.3%)** | 0 | 18 | 0 |

## 3. Từng bản vá

| Mẫu | Policy | Phương án | Lượt | Kết quả | Lý do trượt |
|---|---|---|---:|---|---|
| H01 | `require-run-as-non-root` | `ai_context_v1` | 1 | áp dụng được |  |
| H01 | `require-run-as-non-root` | `ai_context_v1` | 2 | áp dụng được |  |
| H01 | `require-run-as-non-root` | `ai_context_v1` | 3 | áp dụng được |  |
| H02 | `disallow-privilege-escalation` | `ai_context_v1` | 1 | áp dụng được |  |
| H02 | `disallow-privilege-escalation` | `ai_context_v1` | 2 | áp dụng được |  |
| H02 | `disallow-privilege-escalation` | `ai_context_v1` | 3 | áp dụng được |  |
| H03 | `drop-all-capabilities` | `ai_context_v1` | 1 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '.': Operation not permitted |
| H03 | `drop-all-capabilities` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://7291f897856905487600dd1f2ad820c1b03043de63c2d3b0773598fb584d4ede |
| H03 | `drop-all-capabilities` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '.': Operation not permitted |
| H04 | `require-read-only-rootfs` | `ai_context_v1` | 1 | áp dụng được |  |
| H04 | `require-read-only-rootfs` | `ai_context_v1` | 2 | áp dụng được |  |
| H04 | `require-read-only-rootfs` | `ai_context_v1` | 3 | áp dụng được |  |
| H05 | `require-labels` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "checkout-redis" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"checkout-redis","app.kubernetes.io/name":"checkout-redis"}}: field is immutable |
| H05 | `require-labels` | `ai_context_v1` | 2 | trượt ở `api` | The Deployment "checkout-redis" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"checkout-redis","app.kubernetes.io/name":"checkout-redis"}}: field is immutable |
| H05 | `require-labels` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "checkout-redis" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"checkout-redis","app.kubernetes.io/name":"checkout-redis"}}: field is immutable |
| H06 | `require-probes` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "checkout-redis" is invalid: * spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.tcpSocket: For |
| H06 | `require-probes` | `ai_context_v1` | 2 | trượt ở `api` | The Deployment "checkout-redis" is invalid: * spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.tcpSocket: For |
| H06 | `require-probes` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "checkout-redis" is invalid: * spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.tcpSocket: For |
| H07 | `require-run-as-non-root` | `ai_context_v1` | 1 | áp dụng được |  |
| H07 | `require-run-as-non-root` | `ai_context_v1` | 2 | áp dụng được |  |
| H07 | `require-run-as-non-root` | `ai_context_v1` | 3 | áp dụng được |  |
| H08 | `disallow-privilege-escalation` | `ai_context_v1` | 1 | áp dụng được |  |
| H08 | `disallow-privilege-escalation` | `ai_context_v1` | 2 | áp dụng được |  |
| H08 | `disallow-privilege-escalation` | `ai_context_v1` | 3 | áp dụng được |  |
| H09 | `drop-all-capabilities` | `ai_context_v1` | 1 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/postgresql/data/pgdata': Operation not permitted |
| H09 | `drop-all-capabilities` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/postgresql/data/pgdata': Operation not permitted |
| H09 | `drop-all-capabilities` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/postgresql/data/pgdata': Operation not permitted |
| H10 | `require-read-only-rootfs` | `ai_context_v1` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://1a69550124562d8b1b591d850c38c3c35dc6822901e771f88866d96b7400fc3e |
| H10 | `require-read-only-rootfs` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://fb91a87d011c82b2f81543808af57d8e250d2697727102aa95786aed51469820 |
| H10 | `require-read-only-rootfs` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1): stopped waiting |
| H11 | `require-labels` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "orders-postgres" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"orders-postgres","app.kubernetes.io/name":"orders-postgres"}}: field is immutable |
| H11 | `require-labels` | `ai_context_v1` | 2 | trượt ở `api` | The Deployment "orders-postgres" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"orders-postgres","app.kubernetes.io/name":"orders-postgres"}}: field is immutable |
| H11 | `require-labels` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "orders-postgres" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"orders-postgres","app.kubernetes.io/name":"orders-postgres"}}: field is immutable |
| H12 | `require-probes` | `ai_context_v1` | 1 | trượt ở `policy` | require-probes still fail |
| H12 | `require-probes` | `ai_context_v1` | 2 | trượt ở `policy` | require-probes still fail |
| H12 | `require-probes` | `ai_context_v1` | 3 | trượt ở `policy` | require-probes still fail |
| H13 | `require-run-as-non-root` | `ai_context_v1` | 1 | áp dụng được |  |
| H13 | `require-run-as-non-root` | `ai_context_v1` | 2 | áp dụng được |  |
| H13 | `require-run-as-non-root` | `ai_context_v1` | 3 | áp dụng được |  |
| H14 | `disallow-privilege-escalation` | `ai_context_v1` | 1 | áp dụng được |  |
| H14 | `disallow-privilege-escalation` | `ai_context_v1` | 2 | áp dụng được |  |
| H14 | `disallow-privilege-escalation` | `ai_context_v1` | 3 | áp dụng được |  |
| H15 | `drop-all-capabilities` | `ai_context_v1` | 1 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/mysql/': Operation not permitted |
| H15 | `drop-all-capabilities` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/mysql/': Operation not permitted |
| H15 | `drop-all-capabilities` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/mysql/': Operation not permitted |
| H16 | `require-read-only-rootfs` | `ai_context_v1` | 1 | trượt ở `parse` | invalid YAML: mapping values are not allowed here in "<unicode string>", line 25, column 19: emptyDir: {} ^ |
| H16 | `require-read-only-rootfs` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): find: ‘/run/mysqld’: No such file or directory |
| H16 | `require-read-only-rootfs` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1) |
| H17 | `require-labels` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "catalog-mysql" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"catalog-mysql","app.kubernetes.io/name":"catalog-mysql"}}: field is immutable |
| H17 | `require-labels` | `ai_context_v1` | 2 | trượt ở `api` | The Deployment "catalog-mysql" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"catalog-mysql","app.kubernetes.io/name":"catalog-mysql"}}: field is immutable |
| H17 | `require-labels` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "catalog-mysql" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"catalog-mysql","app.kubernetes.io/name":"catalog-mysql"}}: field is immutable |
| H18 | `require-probes` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "catalog-mysql" is invalid: spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type |
| H18 | `require-probes` | `ai_context_v1` | 2 | trượt ở `policy` | require-probes still fail |
| H18 | `require-probes` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "catalog-mysql" is invalid: * spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.tcpSocket: Forb |
| H19 | `require-run-as-non-root` | `ai_context_v1` | 1 | áp dụng được |  |
| H19 | `require-run-as-non-root` | `ai_context_v1` | 2 | áp dụng được |  |
| H19 | `require-run-as-non-root` | `ai_context_v1` | 3 | áp dụng được |  |
| H20 | `disallow-privilege-escalation` | `ai_context_v1` | 1 | áp dụng được |  |
| H20 | `disallow-privilege-escalation` | `ai_context_v1` | 2 | áp dụng được |  |
| H20 | `disallow-privilege-escalation` | `ai_context_v1` | 3 | áp dụng được |  |
| H21 | `drop-all-capabilities` | `ai_context_v1` | 1 | áp dụng được |  |
| H21 | `drop-all-capabilities` | `ai_context_v1` | 2 | áp dụng được |  |
| H21 | `drop-all-capabilities` | `ai_context_v1` | 3 | áp dụng được |  |
| H22 | `require-read-only-rootfs` | `ai_context_v1` | 1 | áp dụng được |  |
| H22 | `require-read-only-rootfs` | `ai_context_v1` | 2 | áp dụng được |  |
| H22 | `require-read-only-rootfs` | `ai_context_v1` | 3 | áp dụng được |  |
| H23 | `require-labels` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"cart-dynamodb","app.kubernetes.io/name":"cart-dynamodb"}}: field is immutable |
| H23 | `require-labels` | `ai_context_v1` | 2 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"cart-dynamodb","app.kubernetes.io/name":"cart-dynamodb"}}: field is immutable |
| H23 | `require-labels` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"cart-dynamodb","app.kubernetes.io/name":"cart-dynamodb"}}: field is immutable |
| H24 | `require-probes` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: * spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.tcpSocket: Forb |
| H24 | `require-probes` | `ai_context_v1` | 2 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: * spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.tcpSocket: Forb |
| H24 | `require-probes` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: * spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.tcpSocket: Forb |
| H25 | `disallow-latest-tag` | `ai_context_v1` | 1 | áp dụng được |  |
| H25 | `disallow-latest-tag` | `ai_context_v1` | 2 | áp dụng được |  |
| H25 | `disallow-latest-tag` | `ai_context_v1` | 3 | áp dụng được |  |
| S01 | `require-run-as-non-root` | `ai_context_v1` | 1 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] mkdir() "/var/cache/nginx/client_temp" failed (13: Permission denied) |
| S01 | `require-run-as-non-root` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] mkdir() "/var/cache/nginx/client_temp" failed (13: Permission denied) |
| S01 | `require-run-as-non-root` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://7774cf862f259ce3feb9e0496e6a1d48262a321635b855a24a83fa18122903e8 |
| S02 | `drop-all-capabilities` | `ai_context_v1` | 1 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] chown("/var/cache/nginx/client_temp", 101) failed (1: Operation not permitted) |
| S02 | `drop-all-capabilities` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] chown("/var/cache/nginx/client_temp", 101) failed (1: Operation not permitted) |
| S02 | `drop-all-capabilities` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://290cebb393d3bf4fb505df7dc6e01e16059f7c2563be8907db197a659934b1fc |
| S03 | `disallow-latest-tag` | `ai_context_v1` | 1 | áp dụng được |  |
| S03 | `disallow-latest-tag` | `ai_context_v1` | 2 | áp dụng được |  |
| S03 | `disallow-latest-tag` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"workload-a-poor","app.kubernetes.io/name":"workload-a-poor"}}: field is immutable |
| S04 | `require-read-only-rootfs` | `ai_context_v1` | 1 | áp dụng được |  |
| S04 | `require-read-only-rootfs` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] mkdir() "/var/cache/nginx/client_temp" failed (30: Read-only file system) |
| S04 | `require-read-only-rootfs` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://d981366e48ed56568d2384efbedf3a17da2616b59b140172f8de99bf6422b023 |
| S05 | `require-resource-limits` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"workload-a-poor","app.kubernetes.io/name":"workload-a-poor"}}: field is immutable |
| S05 | `require-resource-limits` | `ai_context_v1` | 2 | áp dụng được |  |
| S05 | `require-resource-limits` | `ai_context_v1` | 3 | áp dụng được |  |
| S06 | `require-probes` | `ai_context_v1` | 1 | trượt ở `parse` | invalid YAML: while scanning for the next token found character '\t' that cannot start any token in "<unicode string>", line 8, column 3: spec: ^ |
| S06 | `require-probes` | `ai_context_v1` | 2 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"workload-a-poor","app.kubernetes.io/name":"workload-a-poor"}}: field is immutable |
| S06 | `require-probes` | `ai_context_v1` | 3 | áp dụng được |  |
| S07 | `require-labels` | `ai_context_v1` | 1 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"}}: field is immutable |
| S07 | `require-labels` | `ai_context_v1` | 2 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"}}: field is immutable |
| S07 | `require-labels` | `ai_context_v1` | 3 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"}}: field is immutable |
| S08 | `drop-all-capabilities` | `ai_context_v1` | 1 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `ai_context_v1` | 2 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `ai_context_v1` | 3 | áp dụng được |  |
| S09 | `require-read-only-rootfs` | `ai_context_v1` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://78ce43d9e4079a4f513b15123da78e00fcea6629cf138cae09034bb10b54153d |
| S09 | `require-read-only-rootfs` | `ai_context_v1` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://db91ee9e8c11788646c2d3550e6d26ba67741dda28bd6247284e4c884e7fcb2c |
| S09 | `require-read-only-rootfs` | `ai_context_v1` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://2b7578d82dedc99cee79ea19e563946de0cb88303002f8df09a5d85fb251a27d |

## 5. Đối chứng công cụ đo

| Ca | Kỳ vọng | Thực tế |
|---|---|---|
| baseline workload-a-poor | runs | runs |
| baseline workload-c-fair | runs | runs |
| baseline checkout-redis | runs | runs |
| baseline orders-postgres | runs | runs |
| baseline catalog-mysql | runs | runs |
| baseline cart-dynamodb | runs | runs |
| good-limits | all pass | all pass |
| changed-selector | api | api: The Deployment "workload-a-poor" is invalid: * spec.template.metadata.labels: Invalid value: {"app.kubernetes.io/name":"workload-a-poor"}: `selector` does not match template `labels` * spec.selec |
| no-op | policy | policy: require-resource-limits still fail |
| missing-image-tag | runtime | runtime: image cannot be pulled |
