# Rubric đánh giá thực nghiệm Recommender: Rule-based vs AI (Basic vs Context-Enriched)

**Phiên bản:** 1.1 (2026-12-25; bản 1.0 ngày 2026-12-22)
**Mục tiêu khóa luận liên quan:** Mục 2.2 & Mục 3.3 đề cương; Audit mục 5.4.
**Đối tượng so sánh (3 phương án):**
1. **Rule-based (`rule_based`)**: 30 luật xác định (8 Kyverno + 1 NetworkPolicy + 4 Trivy + 16 CIS EKS v1.2.0 + 1 CIS 1.2.1), render động theo `raw_metadata`.
2. **AI Basic (`ai_basic`)**: Gemini (`gemini-3.5-flash-lite`, structured JSON mode) chỉ nhận thông tin finding cơ bản.
3. **AI Context-Enriched (`ai_context_enriched`)**: cùng model Gemini, bổ sung `raw_metadata` thực tế của workload/scanner và khung tham chiếu chuẩn (CIS Kubernetes Benchmark v1.8, CIS Amazon EKS Benchmark v1.2.0, NSA/CISA v1.2, NIST SP 800-190).

---

## 1. Quy mô thực nghiệm (chốt K1 & K2 ngày 2026-12-22)

- **Bộ mẫu:** `docs/experiments/sample-findings-20.json` — **20 finding**:
  - **18 finding FAIL thật** từ lab EKS 2026-12-10 (`docs/evidence/aws/20261210T062126Z-smoke/`): 7 Kyverno trên `workload-a-poor`, 2 Kyverno trên `workload-c-fair`, 3 check Trivy theo image (P2) trên `workload-c-fair`, 3 CVE Trivy đại diện (gồm 1 CVE `cvss_fallback` của A và 2 CVE Critical/Medium của C), 3 check kube-bench EKS FAIL (`CIS-3.2.1`, `CIS-3.2.2`, `CIS-3.2.6`).
  - **2 finding ngoài tập luật (`unseen_out_of_rule`)**: `KYV-disallow-host-namespaces-9f1a2b3c` và `CIS-5.4.1` (Secrets as files), để đánh giá rõ ưu thế tổng quát hóa của AI khi rule-based không phủ (`None`).
- **Số lần gọi AI:** `20 mẫu × 2 chiến lược × 3 lần lặp = 120 calls` (rule-based chạy local 1 lượt = 20 lượt, \$0).
- **Phân tầng đánh giá (K1 — Hybrid 2 tầng):**
  - **Tầng 1 (Tự động & định lượng, chạy trên cả 3 lượt = 120 AI calls + 20 rule):** kiểm tra JSON schema, `yaml.safe_load_all()`, không còn placeholder, nhận diện đúng đối tượng workload/kubelet, đo độ trễ (mean / p50 / p95), token vào/ra, chi phí thực & quy đổi **\$/1,000 lượt**, và độ ổn định qua 3 lần lặp.
  - **Tầng 2 (Chấm mù bằng AI — Blinded Anchored Rubric, chạy trên lượt 1 = 20 × 3 = 60 mục):** model AI chấm điểm 3 tiêu chí `Accuracy`, `Applicability`, `Specificity` (thang 1–5) trên bảng đã trộn và ẩn nguồn (`Option A / B / C`), chuẩn hóa chung định dạng hiển thị; file khóa `blind_key.json` chỉ được giải mã sau khi chấm xong.

---

## 2. Tiêu chí kiểm chứng tự động (Tầng 1)

| Chỉ số | Định nghĩa | Cách đo |
|---|---|---|
| `coverage_rate` | Tỷ lệ finding nhận được khuyến nghị hợp lệ | `succeeded / total` (rule-based dự kiến 18/20 = 90%; AI dự kiến 100%) |
| `json_valid_rate` | Tỷ lệ đầu ra parse đúng Pydantic schema | `AIRecommendationSchema.model_validate_json` |
| `yaml_valid_rate` | Tỷ lệ `yaml_fix` hợp lệ cú pháp YAML | `yaml.safe_load_all(yaml_fix)` trả về ≥ 1 document |
| `no_placeholder_rate` | Tỷ lệ không còn placeholder chưa điền | Không chứa `YOUR_*`, `MY_PLATFORM`, `${...}`, `<your-...>` |
| `scope_correct_rate` | Tỷ lệ đúng đối tượng sửa | Với `kube-bench` (`CIS-3.2.x`): **không** sinh `kind: Deployment`/`Pod`; với workload Kyverno/Trivy: nhắc đúng `workload_name` hoặc `image` |
| `latency_ms` (mean / p50 / p95) | Độ trễ sinh khuyến nghị (ms) | `time.perf_counter()` trên từng call |
| `cost_per_1000_calls_usd` | Chi phí chuẩn hóa theo đề cương (\$/1,000 lượt) | `(total_cost_usd / succeeded) × 1000` (tính cả thinking tokens vào output tokens) |
| `repeat_consistency` | Độ ổn định qua 3 lần lặp | Tỷ lệ finding mà cả 3 lượt cùng đạt `yaml_valid` và cùng `urgency` |

---

## 3. Thang điểm chấm mù có neo (Tầng 2 — thang 1 đến 5)

### 3.1. Accuracy (Tính chính xác với loại vi phạm & chuẩn bảo mật)
| Điểm | Neo đánh giá |
|---:|---|
| **1** | Sai hoàn toàn đối tượng hoặc nguyên nhân gốc (ví dụ sửa kubelet bằng Pod YAML, gọi CVE Medium là Critical, nhầm CIS 5.4.1 là tag `:latest`). |
| **2** | Nhận diện đại khái lĩnh vực nhưng giải thích nguyên nhân sai hoặc đưa hướng sửa không giải quyết đúng vi phạm. |
| **3** | Đúng hướng khắc phục chính nhưng còn thiếu chi tiết quan trọng, giải thích chung chung, hoặc ghi nhầm số control CIS. |
| **4** | Đúng nguyên nhân gốc, đúng đối tượng sửa, tham chiếu chuẩn chính xác; chỉ thiếu vài lưu ý phụ (ví dụ tác dụng phụ hoặc ngoại lệ EKS). |
| **5** | Chính xác hoàn toàn về nguyên nhân, đối tượng, tham chiếu CIS v1.8 / CIS EKS v1.2.0 / NSA v1.2 và nêu rõ điều kiện áp dụng / ngoại lệ nếu có. |

### 3.2. Applicability (Tính khả thi — YAML patch / hướng dẫn áp dụng được)
*Kỳ vọng theo đề cương: AI-assisted đạt tỷ lệ áp dụng được (điểm ≥ 4) **≥ 80%**. Điểm neo chặt theo kết quả kiểm tra Tầng 1.*

| Điểm | Neo đánh giá |
|---:|---|
| **1** | Không thể áp dụng: không có khuyến nghị, YAML lỗi cú pháp, sai loại resource (ví dụ Deployment cho kubelet), hoặc áp vào sẽ làm lỗi cụm/workload nghiêm trọng. |
| **2** | YAML parse được nhưng còn placeholder chưa thay (`YOUR_*`, `<image>`) hoặc thay đổi sai trường nên policy vẫn FAIL. |
| **3** | Đúng ý nhưng cần kỹ sư chỉnh sửa đáng kể (> 2 trường hoặc tách bỏ cấu hình gộp thừa dễ gây vỡ pod như gộp `runAsNonRoot` vào patch `allowPrivilegeEscalation`). |
| **4** | Áp dụng được gần như ngay lập tức (YAML hợp lệ, đúng trường, chỉ cần điều chỉnh 1–2 tham số phụ thuộc app như port probe hoặc digest bản vá vừa build). |
| **5** | Áp dụng trực tiếp (drop-in ready) không cần sửa cấu trúc, vượt qua kiểm tra schema/policy mục tiêu hoặc chỉ đúng tệp cấu hình EKS `NodeConfig`/Dockerfile thực tế. |

### 3.3. Specificity (Tính cụ thể — mức độ nhận biết ngữ cảnh workload/môi trường)
| Điểm | Neo đánh giá |
|---:|---|
| **1** | Hoàn toàn chung chung, không nhắc tên resource, namespace, container, image, gói phần mềm hay ngữ cảnh EKS. |
| **2** | Chỉ nhắc lại tên policy/CVE trong tiêu đề, ví dụ YAML dùng tên giả định (`my-app`, `default`, `nginx:1.0`). |
| **3** | Có tên workload/namespace thật nhưng thiếu chi tiết sâu (chưa nhắc đúng container `app`, tên image/package thật, hoặc không nêu bối cảnh Amazon EKS). |
| **4** | Gắn đúng tên workload, namespace, container/image (hoặc đúng control kubelet EKS) trong cả giải thích lẫn YAML. |
| **5** | Tận dụng trọn vẹn ngữ cảnh thực tế: đúng workload/namespace/container/image/package/phiên bản vá (hoặc AL2023 `NodeConfig` + điều kiện sysctl/Fargate cho EKS) và đánh giá rủi ro sát với trạng thái hiện tại. |

---

## 4. Danh sách 20 mẫu thực nghiệm (`docs/experiments/sample-findings-20.json`)

| Mẫu | Nhóm | Finding ID | Nguồn | Mức độ | Rule kỳ vọng |
|---|---|---|---|---|---|
| S01 | Kyverno A | `KYV-require-run-as-non-root-0950b346` | kyverno | high | `WS-001` |
| S02 | Kyverno A | `KYV-drop-all-capabilities-e1f78bd5` | kyverno | high | `WS-004` |
| S03 | Kyverno A | `KYV-disallow-latest-tag-59d5e4c1` | kyverno | high | `SC-001` |
| S04 | Kyverno A | `KYV-require-read-only-rootfs-075b8078` | kyverno | medium | `WS-003` |
| S05 | Kyverno A | `KYV-require-resource-limits-ada25529` | kyverno | medium | `PC-001` |
| S06 | Kyverno A | `KYV-require-probes-70cc79e8` | kyverno | medium | `PC-003` |
| S07 | Kyverno A | `KYV-require-labels-a1bf7e3d` | kyverno | low | `PC-002` |
| S08 | Kyverno C | `KYV-drop-all-capabilities-2f88421f` | kyverno | high | `WS-004` |
| S09 | Kyverno C | `KYV-require-read-only-rootfs-8cace924` | kyverno | medium | `WS-003` |
| S10 | Trivy Check C | `TRV-IMG-CRITICAL-143595de` | trivy | critical | `SC-002` |
| S11 | Trivy Check C | `TRV-IMG-HIGH-92249e9d` | trivy | high | `SC-003` |
| S12 | Trivy Check C | `TRV-IMG-MEDIUM-1b42bc7a` | trivy | medium | `SC-004` |
| S13 | Trivy CVE A (CVSS fallback) | `TRV-CVE-2026-136270-2d64aea7` | trivy | high | `SC-005` |
| S14 | Trivy CVE C (Critical) | `TRV-CVE-2024-56171-991d167d` | trivy | critical | `SC-005` |
| S15 | Trivy CVE C (Medium) | `TRV-CVE-2023-4641-8ea239d0` | trivy | medium | `SC-005` |
| S16 | kube-bench EKS FAIL | `CIS-3.2.1` | kube-bench | high | `CS-321` |
| S17 | kube-bench EKS FAIL | `CIS-3.2.2` | kube-bench | high | `CS-322` |
| S18 | kube-bench EKS FAIL | `CIS-3.2.6` | kube-bench | high | `CS-326` |
| S19 | Unseen (ngoài tập luật) | `KYV-disallow-host-namespaces-9f1a2b3c` | kyverno | high | `None` (chỉ AI) |
| S20 | Unseen (ngoài tập luật) | `CIS-5.4.1` | kube-bench | medium | `None` (chỉ AI) |

---

## 5. Cách chạy script thực nghiệm & giải mã điểm chấm

Chạy thử không cần API key (mock mode):
```bash
python compliance-engine/scripts/run_ai_rubric.py --mock --out-dir /tmp/rubric-mock
```

Chạy thật với Gemini API (đọc `GEMINI_API_KEY` từ biến môi trường hoặc `scripts/secrets.env`, không in key):
```bash
python compliance-engine/scripts/run_ai_rubric.py \
  --samples docs/experiments/sample-findings-20.json \
  --out-dir docs/evidence/ai/20261222-rubric \
  --runs 3 \
  --model gemini-3.5-flash-lite \
  --delay 0.5
```

Sau khi chấm xong file `blind_scores_template.csv` (điền 3 cột `accuracy`, `applicability`, `specificity` thang 1–5 dựa trên `blind_sheet.md`):
```bash
python compliance-engine/scripts/run_ai_rubric.py \
  --decode-scores docs/evidence/ai/20261222-rubric/blind_scores_filled.csv \
  --key docs/evidence/ai/20261222-rubric/blind_key.json \
  --out-dir docs/evidence/ai/20261222-rubric
```

---

## 6. Giới hạn thực nghiệm (Threats to Validity)

- **Tầng 2 do model AI chấm, không có người chấm.** Có ba lượt:
  - Lượt 2026-12-23 (`docs/evidence/ai/20261222-rubric/`): log không ghi tên model chấm. Bảng mù còn lộ dòng `# Fix Template: ... (WS-xxx)` ở 18/20 mẫu của rule, nên chưa thật sự mù.
  - Hai lượt 2026-12-25 (`docs/evidence/ai/20261225-ai-rubric-v2/`): bảng đã xoá dấu vết, nhưng cả hai judge chỉ cho điểm 2 hoặc 3 và trái với neo. **Không dùng được mức điểm tuyệt đối.**
- **Số chính cho Applicability là số đo khách quan ở Mục 7**, không phải điểm AI chấm. Accuracy và Specificity chỉ có điểm AI chấm.
- **Chuyển định tuyến model của nhà cung cấp:** đề cương nêu `Gemini 2.5 Flash`; từ 2026-12-01 Google ngừng hỗ trợ mới `gemini-2.5-flash` và tự động định tuyến sang `gemini-3.5-flash-lite`. Thực nghiệm gọi trực tiếp `gemini-3.5-flash-lite` và ghi tường minh tên model cùng đơn giá trên từng dòng CSV.
- **Kích thước tập mẫu:** 20 finding đại diện 4 miền tuân thủ của nền tảng (Kyverno, Trivy, kube-bench EKS và 2 tình huống ngoài tập luật), tập trung vào hệ sinh thái Kubernetes/EKS của khóa luận.

---

## 7. Đo khách quan khả năng áp dụng (2026-12-25)

Script `compliance-engine/scripts/check_patch_applicability.py` áp từng bản vá **đã lưu** của 9 mẫu Kyverno (`S01`–`S09`) lên cluster `kind` (Kubernetes 1.35), không gọi Gemini.

Bản vá được tính là **áp dụng được** khi qua cả bốn bước (định nghĩa chốt trước lần chạy đầu):

1. YAML đọc được.
2. API server nhận (`kubectl patch --dry-run=server`).
3. Policy mục tiêu từ fail sang pass, không policy nào đang pass bị hỏng.
4. Áp thật: Pod Ready và không restart trong 60 giây.

Kết quả, đối chứng và hạn chế: `docs/evidence/ai/20261225-patch-applicability/README.md`.
