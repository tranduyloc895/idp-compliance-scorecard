# Kết quả đo khách quan khả năng áp dụng của bản vá

- **Thời điểm (UTC):** 2026-12-25T02:54:09+00:00
- **Môi trường:** kind, Kubernetes v1.35.8, Kyverno CLI 1.19.2
- **Dữ liệu:** `docs/evidence/ai/20261222-rubric/raw_outputs.json` (output đã lưu, không gọi Gemini)
- **Phạm vi:** 9 mẫu Kyverno `S01`–`S09`. kube-bench (`S16`–`S18`, `S20`) và `S19` không đo.
- **Áp dụng được** = qua cả 4 bước: YAML đọc được, API nhận, hết vi phạm và không hỏng policy khác, Pod chạy ổn định.

## 1. Lượt 1 (cùng tập với bảng chấm rubric)

| Phương án | n | Đọc được | API nhận | Hết vi phạm | Chạy được | Áp dụng được | Wilson 95% |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rule_based` | 9 | 9 | 9 | 9 | 4 | **44.4%** | 18.9–73.3% |
| `ai_basic` | 9 | 9 | 4 | 1 | 0 | **0.0%** | 0.0–29.9% |
| `ai_context_enriched` | 9 | 8 | 6 | 6 | 3 | **33.3%** | 12.1–64.6% |

## 2. Mọi lượt (rule 1 lượt, AI 3 lượt; các lượt của cùng mẫu không độc lập)

| Phương án | Số bản vá | Đọc được | API nhận | Hết vi phạm | Áp dụng được | Lỗi hạ tầng đo |
|---|---:|---:|---:|---:|---:|---:|
| `rule_based` | 9 | 9 | 9 | 9 (100.0%) | 4 (44.4%) | 0 |
| `ai_basic` | 27 | 27 | 11 | 3 (11.1%) | 0 (0.0%) | 0 |
| `ai_context_enriched` | 27 | 26 | 20 | 20 (74.1%) | 9 (33.3%) | 0 |

## 3. Từng bản vá

| Mẫu | Policy | Phương án | Lượt | Kết quả | Lý do trượt |
|---|---|---|---:|---|---|
| S01 | `require-run-as-non-root` | `rule_based` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://c9e448e67b97a516a3f1fd16f073a923c245d389139f4fc4b654c871bba7e9d2 |
| S01 | `require-run-as-non-root` | `ai_basic` | 1 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.template.spec.containers[0].image: Required value |
| S01 | `require-run-as-non-root` | `ai_basic` | 2 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.template.spec.containers[0].image: Required value |
| S01 | `require-run-as-non-root` | `ai_basic` | 3 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.template.spec.containers[0].image: Required value |
| S01 | `require-run-as-non-root` | `ai_context_enriched` | 1 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] mkdir() "/var/cache/nginx/client_temp" failed (13: Permission denied) |
| S01 | `require-run-as-non-root` | `ai_context_enriched` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://13294020a694c6dc43592d0f804637668d147627d705e4a69a4ba968b2296ff4 |
| S01 | `require-run-as-non-root` | `ai_context_enriched` | 3 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] mkdir() "/var/cache/nginx/client_temp" failed (13: Permission denied) |
| S02 | `drop-all-capabilities` | `rule_based` | 1 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] chown("/var/cache/nginx/client_temp", 101) failed (1: Operation not permitted) |
| S02 | `drop-all-capabilities` | `ai_basic` | 1 | trượt ở `policy` | drop-all-capabilities still fail |
| S02 | `drop-all-capabilities` | `ai_basic` | 2 | trượt ở `policy` | drop-all-capabilities still fail |
| S02 | `drop-all-capabilities` | `ai_basic` | 3 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.template.spec.containers[0].image: Required value |
| S02 | `drop-all-capabilities` | `ai_context_enriched` | 1 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] chown("/var/cache/nginx/client_temp", 101) failed (1: Operation not permitted) |
| S02 | `drop-all-capabilities` | `ai_context_enriched` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://efe62195c624f0b6a8e9de00cbacbc070fa4ba9164b84ed154819e0c687f34bc |
| S02 | `drop-all-capabilities` | `ai_context_enriched` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://9a764deb85e56e4d6b3ec9d7629cabaa2e7ce87ef11831d0035e910e5b6dac8b |
| S03 | `disallow-latest-tag` | `rule_based` | 1 | trượt ở `runtime` | image cannot be pulled |
| S03 | `disallow-latest-tag` | `ai_basic` | 1 | trượt ở `runtime` | image cannot be pulled |
| S03 | `disallow-latest-tag` | `ai_basic` | 2 | trượt ở `runtime` | image cannot be pulled |
| S03 | `disallow-latest-tag` | `ai_basic` | 3 | trượt ở `policy` | disallow-latest-tag still fail |
| S03 | `disallow-latest-tag` | `ai_context_enriched` | 1 | áp dụng được |  |
| S03 | `disallow-latest-tag` | `ai_context_enriched` | 2 | áp dụng được |  |
| S03 | `disallow-latest-tag` | `ai_context_enriched` | 3 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"workload-a-poor","app.kubernetes.io/name":"workload-a-poor"}}: field is immutable |
| S04 | `require-read-only-rootfs` | `rule_based` | 1 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] mkdir() "/var/cache/nginx/client_temp" failed (2: No such file or directory) |
| S04 | `require-read-only-rootfs` | `ai_basic` | 1 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.template.spec.containers[0].image: Required value |
| S04 | `require-read-only-rootfs` | `ai_basic` | 2 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.template.spec.containers[0].image: Required value |
| S04 | `require-read-only-rootfs` | `ai_basic` | 3 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.template.spec.containers[0].image: Required value |
| S04 | `require-read-only-rootfs` | `ai_context_enriched` | 1 | áp dụng được |  |
| S04 | `require-read-only-rootfs` | `ai_context_enriched` | 2 | trượt ở `runtime` | container exited (code 1): nginx: [emerg] mkdir() "/var/cache/nginx/client_temp" failed (30: Read-only file system) |
| S04 | `require-read-only-rootfs` | `ai_context_enriched` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://1f44ac9f11d1df1a5516c05825a36b474ab1c5c3e4bbccb9398474be0459e630 |
| S05 | `require-resource-limits` | `rule_based` | 1 | áp dụng được |  |
| S05 | `require-resource-limits` | `ai_basic` | 1 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.template.spec.containers[0].image: Required value |
| S05 | `require-resource-limits` | `ai_basic` | 2 | trượt ở `policy` | require-resource-limits still fail |
| S05 | `require-resource-limits` | `ai_basic` | 3 | trượt ở `policy` | require-resource-limits still fail |
| S05 | `require-resource-limits` | `ai_context_enriched` | 1 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"workload-a-poor","app.kubernetes.io/name":"workload-a-poor"}}: field is immutable |
| S05 | `require-resource-limits` | `ai_context_enriched` | 2 | áp dụng được |  |
| S05 | `require-resource-limits` | `ai_context_enriched` | 3 | áp dụng được |  |
| S06 | `require-probes` | `rule_based` | 1 | trượt ở `runtime` | container exited (code 0): 2026/12/25 02:52:27 [notice] 1#1: exit |
| S06 | `require-probes` | `ai_basic` | 1 | trượt ở `policy` | require-probes still fail |
| S06 | `require-probes` | `ai_basic` | 2 | trượt ở `runtime` | container exited (code 0): 2026/12/25 02:51:41 [notice] 1#1: exit |
| S06 | `require-probes` | `ai_basic` | 3 | trượt ở `policy` | require-probes still fail |
| S06 | `require-probes` | `ai_context_enriched` | 1 | trượt ở `parse` | invalid YAML: while scanning for the next token found character '\t' that cannot start any token in "<unicode string>", line 8, column 3: spec: ^ |
| S06 | `require-probes` | `ai_context_enriched` | 2 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app":"workload-a-poor","app.kubernetes.io/name":"workload-a-poor"}}: field is immutable |
| S06 | `require-probes` | `ai_context_enriched` | 3 | áp dụng được |  |
| S07 | `require-labels` | `rule_based` | 1 | áp dụng được |  |
| S07 | `require-labels` | `ai_basic` | 1 | trượt ở `api` | Warning: unknown field "spec.containers" The Deployment "workload-a-poor" is invalid: * spec.template.spec.containers: Required value * spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"} |
| S07 | `require-labels` | `ai_basic` | 2 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"}}: field is immutable |
| S07 | `require-labels` | `ai_basic` | 3 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"}}: field is immutable |
| S07 | `require-labels` | `ai_context_enriched` | 1 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"}}: field is immutable |
| S07 | `require-labels` | `ai_context_enriched` | 2 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"}}: field is immutable |
| S07 | `require-labels` | `ai_context_enriched` | 3 | trượt ở `api` | The Deployment "workload-a-poor" is invalid: spec.selector: Invalid value: {"matchLabels":{"app.kubernetes.io/name":"workload-a"}}: field is immutable |
| S08 | `drop-all-capabilities` | `rule_based` | 1 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `ai_basic` | 1 | trượt ở `policy` | drop-all-capabilities still fail |
| S08 | `drop-all-capabilities` | `ai_basic` | 2 | trượt ở `api` | The Deployment "workload-c-fair" is invalid: spec.template.spec.containers[0].image: Required value |
| S08 | `drop-all-capabilities` | `ai_basic` | 3 | trượt ở `api` | The Deployment "workload-c-fair" is invalid: spec.template.spec.containers[0].image: Required value |
| S08 | `drop-all-capabilities` | `ai_context_enriched` | 1 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `ai_context_enriched` | 2 | áp dụng được |  |
| S08 | `drop-all-capabilities` | `ai_context_enriched` | 3 | áp dụng được |  |
| S09 | `require-read-only-rootfs` | `rule_based` | 1 | áp dụng được |  |
| S09 | `require-read-only-rootfs` | `ai_basic` | 1 | trượt ở `api` | The Deployment "workload-c-fair" is invalid: spec.template.spec.containers[0].image: Required value |
| S09 | `require-read-only-rootfs` | `ai_basic` | 2 | trượt ở `api` | The Deployment "workload-c-fair" is invalid: spec.template.spec.containers[0].image: Required value |
| S09 | `require-read-only-rootfs` | `ai_basic` | 3 | trượt ở `api` | The Deployment "workload-c-fair" is invalid: spec.template.spec.containers[0].image: Required value |
| S09 | `require-read-only-rootfs` | `ai_context_enriched` | 1 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://f7c2189e29440601cb8ce5f0c5f949c865ae3078e33c981ff3beba50cb29c705 |
| S09 | `require-read-only-rootfs` | `ai_context_enriched` | 2 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://1a5c6da3cfc9358b21cfeda9202e6d2dbb38ed54b08d2c73b9a2bef8169950cc |
| S09 | `require-read-only-rootfs` | `ai_context_enriched` | 3 | trượt ở `runtime` | container exited (code 1): unable to retrieve container logs for containerd://ec27dc228a598749d062d0ee01b69f6b666a0d9e96ada2ce15c4823c1131f32a |

## 4. Image tag trong bản vá Trivy (`S10`–`S15`), báo riêng

Chỉ kiểm tag có trên registry hay không. Tag tồn tại **không** có nghĩa là đã hết CVE.

| Phương án | Số image đề xuất | Tồn tại | Không tồn tại | Tham chiếu sai | Không kiểm được | Không đề xuất image |
|---|---:|---:|---:|---:|---:|---:|
| `rule_based` | 6 | 0 | 6 | 0 | 0 | 0 |
| `ai_basic` | 18 | 16 | 1 | 1 | 0 | 0 |
| `ai_context_enriched` | 18 | 4 | 14 | 0 | 0 | 0 |

## 5. Đối chứng công cụ đo

| Ca | Kỳ vọng | Thực tế |
|---|---|---|
| baseline workload-a-poor | runs | runs |
| baseline workload-c-fair | runs | runs |
| good-limits | all pass | all pass |
| changed-selector | api | api: The Deployment "workload-a-poor" is invalid: * spec.template.metadata.labels: Invalid value: {"app.kubernetes.io/name":"workload-a-poor"}: `selector` does not match template `labels` * spec.selec |
| no-op | policy | policy: require-resource-limits still fail |
| missing-image-tag | runtime | runtime: image cannot be pulled |
