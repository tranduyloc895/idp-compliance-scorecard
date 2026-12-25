# Kết quả đo khách quan khả năng áp dụng của bản vá

- **Thời điểm (UTC):** 2026-12-25T03:40:17+00:00
- **Môi trường:** kind, Kubernetes v1.35.8, Kyverno CLI 1.19.2
- **Dữ liệu:** `raw_outputs.json` (output đã lưu, không gọi Gemini)
- **Áp dụng được** = qua cả 4 bước: YAML đọc được, API nhận, hết vi phạm và không hỏng policy khác, Pod chạy ổn định.
- **Không đề xuất bản vá** = chỉ có hướng dẫn dạng comment. **Bản vá hỏng** = có YAML nhưng trượt một trong 4 bước.

## 1. Lượt 1 — tập `held_out`

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rule_v1` | 25 | 21 | 21 | **15 (60.0%)** (Wilson 95%: 40.7–76.6%) | 0 | 10 | 0 |

## 2. Mọi lượt — tập `held_out` (các lượt của cùng mẫu không độc lập)

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rule_v1` | 25 | 21 | 21 | **15 (60.0%)** | 0 | 10 | 0 |

## 1. Lượt 1 — tập `tuned`

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rule_v1` | 9 | 9 | 9 | **4 (44.4%)** (Wilson 95%: 18.9–73.3%) | 0 | 5 | 0 |

## 2. Mọi lượt — tập `tuned` (các lượt của cùng mẫu không độc lập)

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rule_v1` | 9 | 9 | 9 | **4 (44.4%)** | 0 | 5 | 0 |

## 3. Từng bản vá

| Mẫu | Policy | Phương án | Lượt | Kết quả | Lý do trượt |
|---|---|---|---:|---|---|
| H01 | `require-run-as-non-root` | `rule_v1` | 1 | áp dụng được |  |
| H02 | `disallow-privilege-escalation` | `rule_v1` | 1 | áp dụng được |  |
| H03 | `drop-all-capabilities` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://6bb2b9c440de35f6c2f1057e9cf57fb930754533e174dc97e2e6d7ad4ea87290 |
| H04 | `require-read-only-rootfs` | `rule_v1` | 1 | áp dụng được |  |
| H05 | `require-labels` | `rule_v1` | 1 | áp dụng được |  |
| H06 | `require-probes` | `rule_v1` | 1 | trượt ở `api` | The Deployment "checkout-redis" is invalid: * spec.template.spec.containers[0].livenessProbe.httpGet: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.httpGet: Forbidd |
| H07 | `require-run-as-non-root` | `rule_v1` | 1 | áp dụng được |  |
| H08 | `disallow-privilege-escalation` | `rule_v1` | 1 | áp dụng được |  |
| H09 | `drop-all-capabilities` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://4aa5c9e10d9266f0ed45b9ac7ca223e6fea0ec1996a038f567deecae36f2be7f |
| H10 | `require-read-only-rootfs` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://624863f95bd91733298ab256583d6f8312c6f88855b8cf1c491e6f37e023338c |
| H11 | `require-labels` | `rule_v1` | 1 | áp dụng được |  |
| H12 | `require-probes` | `rule_v1` | 1 | trượt ở `api` | The Deployment "orders-postgres" is invalid: * spec.template.spec.containers[0].livenessProbe.httpGet: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.httpGet: Forbid |
| H13 | `require-run-as-non-root` | `rule_v1` | 1 | áp dụng được |  |
| H14 | `disallow-privilege-escalation` | `rule_v1` | 1 | áp dụng được |  |
| H15 | `drop-all-capabilities` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://26e572f1b80df7033dd914612f27b3100fc9a4a1b573cece58c8bb5ecac52734 |
| H16 | `require-read-only-rootfs` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 1): 2026-12-25 03:37:02+00:00 [ERROR] [Entrypoint]: Unable to start server. |
| H17 | `require-labels` | `rule_v1` | 1 | áp dụng được |  |
| H18 | `require-probes` | `rule_v1` | 1 | trượt ở `api` | The Deployment "catalog-mysql" is invalid: * spec.template.spec.containers[0].livenessProbe.httpGet: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.httpGet: Forbidde |
| H19 | `require-run-as-non-root` | `rule_v1` | 1 | áp dụng được |  |
| H20 | `disallow-privilege-escalation` | `rule_v1` | 1 | áp dụng được |  |
| H21 | `drop-all-capabilities` | `rule_v1` | 1 | áp dụng được |  |
| H22 | `require-read-only-rootfs` | `rule_v1` | 1 | áp dụng được |  |
| H23 | `require-labels` | `rule_v1` | 1 | áp dụng được |  |
| H24 | `require-probes` | `rule_v1` | 1 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: * spec.template.spec.containers[0].livenessProbe.tcpSocket: Forbidden: may not specify more than 1 handler type * spec.template.spec.containers[0].readinessProbe.tcpSocket: Forb |
| H25 | `disallow-latest-tag` | `rule_v1` | 1 | trượt ở `runtime` | image cannot be pulled |
| S01 | `require-run-as-non-root` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://3eede8c5df39f5b309d87659af302057bca152e77724b6052b1771849e199720 |
| S02 | `drop-all-capabilities` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] chown("/var/cache/nginx/client_temp", 101) failed (1: Operation not permitted) |
| S03 | `disallow-latest-tag` | `rule_v1` | 1 | trượt ở `runtime` | image cannot be pulled |
| S04 | `require-read-only-rootfs` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://64b0691e7e8b75374b6f7f2e076a7fe30796da9ce6248d287c48f8517cf649fd |
| S05 | `require-resource-limits` | `rule_v1` | 1 | áp dụng được |  |
| S06 | `require-probes` | `rule_v1` | 1 | trượt ở `runtime` | container exited (code 0): 2026/12/25 03:39:11 [notice] 1#1: exit |
| S07 | `require-labels` | `rule_v1` | 1 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `rule_v1` | 1 | áp dụng được |  |
| S09 | `require-read-only-rootfs` | `rule_v1` | 1 | áp dụng được |  |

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
