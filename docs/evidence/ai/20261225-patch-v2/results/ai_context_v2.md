# Kết quả đo khách quan khả năng áp dụng của bản vá

- **Thời điểm (UTC):** 2026-12-25T03:50:52+00:00
- **Môi trường:** kind, Kubernetes v1.35.8, Kyverno CLI 1.19.2
- **Dữ liệu:** `raw_outputs.json` (output đã lưu, không gọi Gemini)
- **Áp dụng được** = qua cả 4 bước: YAML đọc được, API nhận, hết vi phạm và không hỏng policy khác, Pod chạy ổn định.
- **Không đề xuất bản vá** = chỉ có hướng dẫn dạng comment. **Bản vá hỏng** = có YAML nhưng trượt một trong 4 bước.

## 1. Lượt 1 — tập `held_out`

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ai_context_v2` | 25 | 23 | 19 | **16 (64.0%)** (Wilson 95%: 44.5–79.8%) | 0 | 9 | 0 |

## 2. Mọi lượt — tập `held_out` (các lượt của cùng mẫu không độc lập)

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ai_context_v2` | 75 | 70 | 58 | **47 (62.7%)** | 0 | 28 | 0 |

## 1. Lượt 1 — tập `tuned`

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ai_context_v2` | 9 | 9 | 9 | **6 (66.7%)** (Wilson 95%: 35.4–87.9%) | 0 | 3 | 0 |

## 2. Mọi lượt — tập `tuned` (các lượt của cùng mẫu không độc lập)

| Phương án | n | API nhận | Hết vi phạm | **Áp dụng được** | Không đề xuất bản vá | Bản vá hỏng | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ai_context_v2` | 27 | 27 | 27 | **19 (70.4%)** | 0 | 8 | 0 |

## 3. Từng bản vá

| Mẫu | Policy | Phương án | Lượt | Kết quả | Lý do trượt |
|---|---|---|---:|---|---|
| H01 | `require-run-as-non-root` | `ai_context_v2` | 1 | áp dụng được |  |
| H01 | `require-run-as-non-root` | `ai_context_v2` | 2 | áp dụng được |  |
| H01 | `require-run-as-non-root` | `ai_context_v2` | 3 | áp dụng được |  |
| H02 | `disallow-privilege-escalation` | `ai_context_v2` | 1 | áp dụng được |  |
| H02 | `disallow-privilege-escalation` | `ai_context_v2` | 2 | áp dụng được |  |
| H02 | `disallow-privilege-escalation` | `ai_context_v2` | 3 | áp dụng được |  |
| H03 | `drop-all-capabilities` | `ai_context_v2` | 1 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '.': Operation not permitted |
| H03 | `drop-all-capabilities` | `ai_context_v2` | 2 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '.': Operation not permitted |
| H03 | `drop-all-capabilities` | `ai_context_v2` | 3 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '.': Operation not permitted |
| H04 | `require-read-only-rootfs` | `ai_context_v2` | 1 | trượt ở `api` | The Deployment "checkout-redis" is invalid: * spec.template.spec.volumes[0].persistentVolumeClaim: Forbidden: may not specify more than 1 volume type * spec.template.spec.containers[0].volumeMounts[0].name: Not found: "d |
| H04 | `require-read-only-rootfs` | `ai_context_v2` | 2 | trượt ở `api` | The Deployment "checkout-redis" is invalid: * spec.template.spec.volumes[0].persistentVolumeClaim: Forbidden: may not specify more than 1 volume type * spec.template.spec.containers[0].volumeMounts[0].name: Not found: "d |
| H04 | `require-read-only-rootfs` | `ai_context_v2` | 3 | trượt ở `api` | The Deployment "checkout-redis" is invalid: * spec.template.spec.volumes[0].persistentVolumeClaim: Forbidden: may not specify more than 1 volume type * spec.template.spec.containers[0].volumeMounts[0].name: Not found: "d |
| H05 | `require-labels` | `ai_context_v2` | 1 | áp dụng được |  |
| H05 | `require-labels` | `ai_context_v2` | 2 | áp dụng được |  |
| H05 | `require-labels` | `ai_context_v2` | 3 | áp dụng được |  |
| H06 | `require-probes` | `ai_context_v2` | 1 | trượt ở `policy` | require-probes still fail |
| H06 | `require-probes` | `ai_context_v2` | 2 | trượt ở `policy` | require-probes still fail |
| H06 | `require-probes` | `ai_context_v2` | 3 | trượt ở `policy` | require-probes still fail |
| H07 | `require-run-as-non-root` | `ai_context_v2` | 1 | áp dụng được |  |
| H07 | `require-run-as-non-root` | `ai_context_v2` | 2 | áp dụng được |  |
| H07 | `require-run-as-non-root` | `ai_context_v2` | 3 | áp dụng được |  |
| H08 | `disallow-privilege-escalation` | `ai_context_v2` | 1 | áp dụng được |  |
| H08 | `disallow-privilege-escalation` | `ai_context_v2` | 2 | áp dụng được |  |
| H08 | `disallow-privilege-escalation` | `ai_context_v2` | 3 | áp dụng được |  |
| H09 | `drop-all-capabilities` | `ai_context_v2` | 1 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/postgresql/data/pgdata': Operation not permitted |
| H09 | `drop-all-capabilities` | `ai_context_v2` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://ed26a99dfdcda9b2715b48a53102165b37e268ad50972d20ae2452987b6d19eb |
| H09 | `drop-all-capabilities` | `ai_context_v2` | 3 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/postgresql/data/pgdata': Operation not permitted |
| H10 | `require-read-only-rootfs` | `ai_context_v2` | 1 | áp dụng được |  |
| H10 | `require-read-only-rootfs` | `ai_context_v2` | 2 | áp dụng được |  |
| H10 | `require-read-only-rootfs` | `ai_context_v2` | 3 | áp dụng được |  |
| H11 | `require-labels` | `ai_context_v2` | 1 | áp dụng được |  |
| H11 | `require-labels` | `ai_context_v2` | 2 | áp dụng được |  |
| H11 | `require-labels` | `ai_context_v2` | 3 | áp dụng được |  |
| H12 | `require-probes` | `ai_context_v2` | 1 | trượt ở `policy` | require-probes still fail |
| H12 | `require-probes` | `ai_context_v2` | 2 | trượt ở `policy` | require-probes still fail |
| H12 | `require-probes` | `ai_context_v2` | 3 | trượt ở `policy` | require-probes still fail |
| H13 | `require-run-as-non-root` | `ai_context_v2` | 1 | áp dụng được |  |
| H13 | `require-run-as-non-root` | `ai_context_v2` | 2 | áp dụng được |  |
| H13 | `require-run-as-non-root` | `ai_context_v2` | 3 | áp dụng được |  |
| H14 | `disallow-privilege-escalation` | `ai_context_v2` | 1 | áp dụng được |  |
| H14 | `disallow-privilege-escalation` | `ai_context_v2` | 2 | áp dụng được |  |
| H14 | `disallow-privilege-escalation` | `ai_context_v2` | 3 | áp dụng được |  |
| H15 | `drop-all-capabilities` | `ai_context_v2` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://3e7da44eeb5a12fbc72eb0fee0f5b59148f0fe13503d1403797b4b37cdfff3cb |
| H15 | `drop-all-capabilities` | `ai_context_v2` | 2 | trượt ở `runtime` | container exited (code 1): chown: changing ownership of '/var/lib/mysql/': Operation not permitted |
| H15 | `drop-all-capabilities` | `ai_context_v2` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://12a8275cf0b6b37f839bcf784a43881c5a356ce9d824c7b28e0f04b650ec00db |
| H16 | `require-read-only-rootfs` | `ai_context_v2` | 1 | áp dụng được |  |
| H16 | `require-read-only-rootfs` | `ai_context_v2` | 2 | trượt ở `runtime` | not Ready after 150s (pod not scheduled) |
| H16 | `require-read-only-rootfs` | `ai_context_v2` | 3 | trượt ở `runtime` | not Ready after 150s (pod not scheduled) |
| H17 | `require-labels` | `ai_context_v2` | 1 | áp dụng được |  |
| H17 | `require-labels` | `ai_context_v2` | 2 | áp dụng được |  |
| H17 | `require-labels` | `ai_context_v2` | 3 | áp dụng được |  |
| H18 | `require-probes` | `ai_context_v2` | 1 | trượt ở `policy` | require-probes still fail |
| H18 | `require-probes` | `ai_context_v2` | 2 | trượt ở `policy` | require-probes still fail |
| H18 | `require-probes` | `ai_context_v2` | 3 | trượt ở `policy` | require-probes still fail |
| H19 | `require-run-as-non-root` | `ai_context_v2` | 1 | áp dụng được |  |
| H19 | `require-run-as-non-root` | `ai_context_v2` | 2 | áp dụng được |  |
| H19 | `require-run-as-non-root` | `ai_context_v2` | 3 | áp dụng được |  |
| H20 | `disallow-privilege-escalation` | `ai_context_v2` | 1 | áp dụng được |  |
| H20 | `disallow-privilege-escalation` | `ai_context_v2` | 2 | áp dụng được |  |
| H20 | `disallow-privilege-escalation` | `ai_context_v2` | 3 | áp dụng được |  |
| H21 | `drop-all-capabilities` | `ai_context_v2` | 1 | áp dụng được |  |
| H21 | `drop-all-capabilities` | `ai_context_v2` | 2 | áp dụng được |  |
| H21 | `drop-all-capabilities` | `ai_context_v2` | 3 | áp dụng được |  |
| H22 | `require-read-only-rootfs` | `ai_context_v2` | 1 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: * spec.template.spec.volumes[0].persistentVolumeClaim: Forbidden: may not specify more than 1 volume type * spec.template.spec.containers[0].volumeMounts[0].name: Not found: "da |
| H22 | `require-read-only-rootfs` | `ai_context_v2` | 2 | áp dụng được |  |
| H22 | `require-read-only-rootfs` | `ai_context_v2` | 3 | trượt ở `api` | The Deployment "cart-dynamodb" is invalid: * spec.template.spec.volumes[0].persistentVolumeClaim: Forbidden: may not specify more than 1 volume type * spec.template.spec.containers[0].volumeMounts[0].name: Not found: "da |
| H23 | `require-labels` | `ai_context_v2` | 1 | áp dụng được |  |
| H23 | `require-labels` | `ai_context_v2` | 2 | áp dụng được |  |
| H23 | `require-labels` | `ai_context_v2` | 3 | áp dụng được |  |
| H24 | `require-probes` | `ai_context_v2` | 1 | trượt ở `policy` | require-probes still fail |
| H24 | `require-probes` | `ai_context_v2` | 2 | trượt ở `policy` | require-probes still fail |
| H24 | `require-probes` | `ai_context_v2` | 3 | trượt ở `policy` | require-probes still fail |
| H25 | `disallow-latest-tag` | `ai_context_v2` | 1 | áp dụng được |  |
| H25 | `disallow-latest-tag` | `ai_context_v2` | 2 | áp dụng được |  |
| H25 | `disallow-latest-tag` | `ai_context_v2` | 3 | áp dụng được |  |
| S01 | `require-run-as-non-root` | `ai_context_v2` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://43f8164f954893e399ddbf5568a390d81aa9d1d81c15d79ef588263647c354df |
| S01 | `require-run-as-non-root` | `ai_context_v2` | 2 | áp dụng được |  |
| S01 | `require-run-as-non-root` | `ai_context_v2` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://5ffd34f96f40b99ef017cb032b585ed5312f93a8e9160246e2f152a8909abe96 |
| S02 | `drop-all-capabilities` | `ai_context_v2` | 1 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] chown("/var/cache/nginx/client_temp", 101) failed (1: Operation not permitted) |
| S02 | `drop-all-capabilities` | `ai_context_v2` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://c74e33dbae4c59decc0766a3c73e5439e8e97d1a39dcb19075a7749311862438 |
| S02 | `drop-all-capabilities` | `ai_context_v2` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://cdbec97d3d00f67a9bf9e1d80026ea86b5bb7bb746fd366be5ca222b9772680e |
| S03 | `disallow-latest-tag` | `ai_context_v2` | 1 | áp dụng được |  |
| S03 | `disallow-latest-tag` | `ai_context_v2` | 2 | áp dụng được |  |
| S03 | `disallow-latest-tag` | `ai_context_v2` | 3 | áp dụng được |  |
| S04 | `require-read-only-rootfs` | `ai_context_v2` | 1 | áp dụng được |  |
| S04 | `require-read-only-rootfs` | `ai_context_v2` | 2 | áp dụng được |  |
| S04 | `require-read-only-rootfs` | `ai_context_v2` | 3 | áp dụng được |  |
| S05 | `require-resource-limits` | `ai_context_v2` | 1 | áp dụng được |  |
| S05 | `require-resource-limits` | `ai_context_v2` | 2 | áp dụng được |  |
| S05 | `require-resource-limits` | `ai_context_v2` | 3 | áp dụng được |  |
| S06 | `require-probes` | `ai_context_v2` | 1 | áp dụng được |  |
| S06 | `require-probes` | `ai_context_v2` | 2 | áp dụng được |  |
| S06 | `require-probes` | `ai_context_v2` | 3 | áp dụng được |  |
| S07 | `require-labels` | `ai_context_v2` | 1 | áp dụng được |  |
| S07 | `require-labels` | `ai_context_v2` | 2 | áp dụng được |  |
| S07 | `require-labels` | `ai_context_v2` | 3 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `ai_context_v2` | 1 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `ai_context_v2` | 2 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `ai_context_v2` | 3 | áp dụng được |  |
| S09 | `require-read-only-rootfs` | `ai_context_v2` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://37e3169b6637a649c1a97636daddb11cb056c2450cb3613719e85f5a89181194 |
| S09 | `require-read-only-rootfs` | `ai_context_v2` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://f6ec2b65008cadeea265fdc781d30dd360adbc0c35ecc5681fc3564ad6301a3d |
| S09 | `require-read-only-rootfs` | `ai_context_v2` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://8006e7365f7e77cf5632c100e6858f4f6ebc846ce7188ae551b672f23dced01e |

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
