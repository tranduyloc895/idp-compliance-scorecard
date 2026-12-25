# Buổi 8 — Sửa AI Summary, đo lại tỷ lệ áp dụng được, Lab 8 (lập 2026-12-25)

File này tự đủ: bối cảnh, quyết định, việc cần làm, điều kiện xong và quy tắc.
Phạm vi: đề cương 2.2 (AI-Assisted Remediation), 3.3.2, 3.3.3; audit 5.4 và phần NetworkPolicy của 5.5.
**Ngoài phạm vi:** viết quyển khóa luận và slide (làm riêng sau).

## Prompt để dán

```text
Làm buổi 8. Đọc docs/plans/session-8-ai-hardening-lab-8.md và làm đúng theo file đó.
Tôi đồng ý các quyết định D1–D6 trong mục 2.
Bắt đầu bằng mục 4 (Nắm context), tóm tắt 5–8 dòng, rồi làm Bước 0 và PR 1.
Xong mỗi PR thì dừng, báo theo mẫu ở mục 8 và chờ tôi trả lời.
Hỏi tôi trước khi: merge, push code lên main, xoá nhánh remote, tạo hay huỷ tài nguyên AWS, gọi Gemini thật.
Không đọc, in hay ghi giá trị secret. Không báo "xong" khi chưa có bằng chứng kèm đường dẫn file.
Phần chấm mù Tầng 2 bạn làm hết, tôi không chấm. Tôi đồng ý cho dùng 2 subagent độc lập để chấm theo Bước 0.
Luôn ghi rõ điểm này do AI chấm, không ghi hay ngụ ý là có người chấm.
```

## 1. Vì sao cần buổi này

Kiểm ngày 2026-12-25 trên `main` `a466c2a`.

### 1.1. AI Summary và Remediation Plan nhận sai dữ liệu

| # | Lỗi | Vị trí | Bằng chứng |
|---|---|---|---|
| 1 | Lấy 10 finding FAIL đầu theo thứ tự DB, không xếp theo mức độ | `compliance-engine/app/recommender/ai_recommender.py`, `generate_summary` | Lab 6: cụm có 21 Critical, 131 High (`docs/evidence/aws/20261223T033000Z-lab6/cluster-scores.json`), nhưng summary chỉ nêu finding Medium và kết luận `moderate` (`ai-summary-cold.json` cùng thư mục) |
| 2 | Số Critical/High/Medium/Low đưa vào prompt chỉ đếm trong 10 finding đó | như trên | Như trên |
| 3 | Lấy scan và điểm mới nhất **kể cả scan của một namespace**, trong khi prompt gọi là "production cluster" | `compliance-engine/app/api/routes/ai_analysis.py`, `_get_latest_completed_scan_id`, `_load_latest_score` | Lab 7: summary ghi 8.0/100, điểm cụm là 21.6 (`docs/evidence/aws/20261224T041531Z-lab7/ec2-proxy-ai-summary.json`, `ec2-proxy-scores-cluster.json`). 8.0 nhiều khả năng là điểm `retail-store` (7.98 ở lab 6), chưa kiểm trong DB |
| 4 | `generated_at` do model tự điền | `AISummary`, `RemediationPlan` | Hai file summary ghi 2026-03-31 và 2026-03-30 |
| 5 | `trend_prediction` do model đoán, prompt không có lịch sử điểm | `prompts.py` | `declining` ở lab 7 |
| 6 | `severity` trả về viết hoa, panel tra khoá viết thường nên hiện icon ⚪ | `AISummaryPanel.tsx` | `"MEDIUM"`, `"HIGH"` trong hai file trên |
| 7 | Remediation Plan lấy 20 finding FAIL đầu, cũng không xếp mức độ | `generate_remediation_plan` | Đọc code |

### 1.2. Con số "AI áp dụng được 80%" chưa vững

- 16/20 mẫu đạt ≥ 4, vừa chạm mục tiêu ≥ 80% của đề cương. Khoảng tin cậy Wilson 95% là khoảng 58–92%. Mất một mẫu là còn 75%.
- Điểm do **một** lượt model AI chấm, không có lượt thứ hai để đối chiếu. Log không ghi tên model đã chấm.
- **Bảng cũ chưa thật sự mù:** 18/20 bản vá của rule còn dòng `# Fix Template: ... (WS-001)` trong YAML, nên người chấm nhận ra ngay đâu là rule-based.
- Tầng 1 chỉ kiểm YAML parse được và đúng tên đối tượng, **chưa áp bản vá vào manifest nào**. Audit 5.4 yêu cầu đo bằng kiểm tra hoặc apply thực tế.
- Xem nhanh `raw_outputs.json` thấy hai loại lỗi mà Tầng 1 không bắt được:
  - Bản vá đổi `spec.selector.matchLabels` của Deployment. Trường này không sửa được sau khi tạo, nên API server sẽ từ chối. Có ở cả `ai_basic` và `ai_context_enriched`, và **ít nhất một mẫu như vậy đang được chấm 4**. Mã mẫu không ghi ở đây để không lộ cho lượt chấm mới.
  - Image tag không chắc tồn tại. Rule `SC-001` luôn sinh tag `<repo>:pinned` (`rules.py`, biến `pinned_image`).
- Vì vậy phải chuẩn bị trước khả năng con số cuối **thấp hơn 80%**. Đó là kết quả hợp lệ và phải báo đúng.

### 1.3. Bằng chứng còn thiếu trên EC2

- Ảnh đăng nhập GitHub OAuth chỉ có ở bản local. Lab 7 chỉ chứng minh guest bị từ chối (403) và API hoạt động.
- Ảnh dashboard trên EC2 mới nhất là 2026-12-07, trước khi đổi cách chấm (B 69.23) và trước khi có AI.
- Service `live` ở lab 7 render bằng script, không phải từ `/create`. Chưa có một lần chạy nào đi trọn chuỗi `/create` trên EC2 → CI → EKS → điểm → dashboard.

## 2. Quyết định (có hiệu lực khi người dùng dán prompt ở trên)

| Mã | Quyết định | Lý do |
|---|---|---|
| D1 | AI Summary và Remediation Plan luôn nói về **scan toàn cụm mới nhất** (`scans.namespace_filter IS NULL`), điểm lấy từ **cùng scan đó** với `scope=cluster` | Panel nằm ở trang cụm, cạnh điểm của `/scores` |
| D2 | Số đếm, thời điểm, xu hướng do **server** tính. Model chỉ viết nhận xét và chọn ưu tiên | Những giá trị này có sẵn, không có lý do để model đoán |
| D3 | Đo bản vá trên **output đã lưu** của thực nghiệm 2026-12-22. Không sửa prompt hay rule trước khi đo | Sửa trước rồi đo thì không còn là kết quả của thực nghiệm đã báo |
| D4 | **AI chấm toàn bộ**, người dùng không chấm. Hai subagent độc lập, mỗi subagent một bảng xáo riêng đã xoá dấu vết nguồn. Số chính về khả năng áp dụng là **số đo khách quan của PR 2**; điểm AI chấm là số phụ | Người dùng chọn 2026-12-25. AI chấm AI là bằng chứng yếu hơn người chấm, nên cần số đo không phụ thuộc người hay model chấm |
| D5 | NetworkPolicy: **ghi là giới hạn**, không thêm policy thứ 9 | Thêm policy làm đổi điểm mọi workload và phải đo lại toàn bộ A/B/C |
| D6 | Không đổi công thức chấm điểm, ngưỡng, hay manifest A/B/C | Giữ số đã đo ở lab 6 và 7 |

## 3. Người dùng chuẩn bị

Không cần làm gì cho phần chấm điểm. Chỉ cần cho Lab 8:

- PAT scaffolder trong SSM còn hạn.
- Có mặt để đăng nhập GitHub (agent không nhập mật khẩu) và trả lời các câu hỏi xác nhận.
- Mở được phần mềm quay màn hình, nếu muốn có video demo.

## 4. Nắm context

1. `CLAUDE.md`, `GEMINI.md`.
2. `docs/experiments/ai-rubric.md`; `docs/evidence/ai/20261222-rubric/summary.md`.
3. `context/2026-12-22_ai-recommender-tracking-rubric.md`, `context/2026-12-23_aws-lab-6-ai-q1-e2e.md`, `context/2026-12-24_lab7-idp-core-completion.md`.
4. `docs/SETUP.md` mục "Backstage trên EC2" và Troubleshooting; `docs/plans/lab-6-session-prompt.md` mục "Bài học môi trường".
5. Chỉ đọc: `git status`, `gh pr list`, `gh run list --limit 6`.

## 5. Các bước

### Bước 0 — Dọn và chấm mù bằng AI

- [ ] Sửa chỗ còn ghi `demo`/`live` được giữ lại: `CLAUDE.md` (chỉ trên máy, git ignore; còn 8 repo ECR), dòng #27 trong `context/2026-11-15_testable-rebuild-progress.md`.
- [ ] `context/2026-12-24_cleanup-golden-demo-live.md` đang để ngoài git theo ý người dùng. Không tự commit.
- [ ] Bốn nhánh remote còn sót: `chore/cleanup-golden-demo-live`, `feat/ai-recommender`, `feat/ai-rules`, `golden/live`. Xác nhận PR tương ứng đã merge (#32, #25, #24, #31), rồi **hỏi trước khi xoá**.
- [ ] **Tạo hai bảng mù mới** từ `raw_outputs.json`, **không gọi Gemini**. `run_ai_rubric.py` có `_write_blind_packet(..., seed)` nhưng chưa có cờ dựng lại từ dữ liệu đã lưu: thêm cờ `--rebuild-blind` kèm test. Hai seed khác nhau và khác 42. Ghi vào `docs/evidence/ai/<ngày>-ai-rubric-v2/`. Phần code đi cùng PR 2.
  - Xoá dấu vết nguồn bằng cùng một phép chuẩn hoá cho cả ba phương án: bỏ dòng `# Fix Template`, `# Reference`, `# Target` và mã rule trong YAML; giữ nguyên các ghi chú có nội dung và toàn bộ YAML còn lại.
  - Test: không còn `Fix Template` hay mã `WS-/SC-/PC-/CS-/CIS-EKS` do rule sinh ra; YAML sau khi parse giống hệt bản gốc.
  - Để key ở thư mục scratchpad ngoài repo cho tới khi hai bảng điểm đã lưu.
- [ ] **Hai subagent chấm độc lập**, mỗi subagent một bảng. Không dùng fork, vì fork mang theo ngữ cảnh đã biết đáp án. Mỗi subagent:
  - Chỉ nhận: bảng mù, thang điểm (đúng mục 3 của `ai-rubric.md`, chép ra file riêng), manifest gốc của workload A và C đã bỏ comment.
  - Bị cấm mở file khác trong repo, chạy `graphify`, hay tìm key. Prompt không nêu số 80%, không nêu lỗi `selector` hay tag `:pinned`, không nói đang so rule với AI.
  - Chấm đủ 60 dòng, mỗi dòng có lý do ngắn, ghi vào CSV của mình.
  - Phiên chính không tự chấm, vì đã đọc plan này nên biết trước các lỗi nghi ngờ.
- [ ] Kiểm mỗi CSV: đủ 60 dòng, điểm nguyên 1–5, không trống. Thiếu thì yêu cầu chính subagent đó bổ sung, không tự điền.
- [ ] Ghi vào evidence: tên model chấm, thời điểm, nguyên văn prompt, seed, và danh sách file subagent đã mở nếu xem được. Hai CSV phải được lưu **trước** khi giải mã và trước khi có kết quả PR 2.

### PR 1 — `fix/ai-summary-inputs` (audit 5.4)

Viết test tái hiện lỗi **trước** (test đỏ), rồi mới sửa.

- [ ] **Chọn scan:** một hàm dùng chung trả về scan toàn cụm hoàn thành mới nhất; finding và điểm cùng lấy theo `scan_id` đó. Chưa có scan toàn cụm thì trả 404 với thông báo rõ. Xử lý scan `valid=false` giống cách `/scores` đang làm và ghi `coverage` vào prompt.
- [ ] `batch-analyze` cũng dùng `_get_latest_completed_scan_id` khi thiếu `scan_id`: kiểm xem có cùng lỗi không, sửa nếu có.
- [ ] **Số đếm:** tính trên toàn bộ FAIL có `finding_type=check` của scan, phải khớp `critical_violations` và `high_violations` của `/scores`. CVE (`vulnerability`) chỉ để tham khảo, không cộng vào số đếm.
- [ ] **Danh sách đưa vào prompt:** xếp Critical → High → Medium → Low, thứ tự ổn định. Gộp các finding cùng policy/check thành một dòng kèm số workload bị ảnh hưởng, để một policy lặp nhiều lần không chiếm hết chỗ. Mỗi dòng có tên workload và namespace. Dùng chung hàm này cho Remediation Plan.
- [ ] **Server tự điền:** `generated_at`; `trend_prediction` tính từ hai scan toàn cụm hợp lệ gần nhất, không đủ dữ liệu thì `null` và panel ẩn đi. Bỏ hai trường này khỏi schema gửi Gemini.
- [ ] **Kiểm output:** `severity` về chữ thường; bỏ `finding_id` không có trong đầu vào và ghi log số lượng đã bỏ.
- [ ] **Cache:** đổi tiền tố key để không đọc lại bản cũ.
- [ ] **Hợp đồng API:** cập nhật kiểu trong `ComplianceApi.ts` và panel; chạy `yarn contract:build`, `scripts/contract-check.mjs`. Panel ghi rõ `scan_id` và phạm vi "toàn cụm".
- [ ] **Test tối thiểu:** 21 Critical nằm sau 15 Medium trong DB thì vẫn vào prompt và đếm đúng 21; có scan namespace mới hơn scan cụm thì vẫn dùng scan cụm; `generated_at` do model trả về bị bỏ qua; một policy lặp 87 lần không đẩy policy khác ra ngoài; `finding_id` bịa bị loại.

**Xong khi:** `pytest` và CI `validate` xanh, có link run. Kiểm với Gemini thật để ở Lab 8.

### PR 2 — `feat/patch-applicability-check` (audit 5.4)

Đo khách quan trên bản vá đã lưu, không gọi Gemini, không cần AWS. Máy dev không có Docker nên phần cần cluster chạy trong GitHub Actions bằng `kind`.

**Mẫu đo:** 9 mẫu Kyverno trên workload A và C (`S01`–`S09`), gồm 9 bản vá rule, 27 `ai_basic`, 27 `ai_context_enriched`; tổng 63. `S19` là tình huống dựng thêm, manifest A không có vi phạm đó, nên không đo. kube-bench (`S16`–`S18`, `S20`) không áp được trên `kind`: ghi "không đo", không tính là đạt.

- [ ] Script `compliance-engine/scripts/check_patch_applicability.py` cho mỗi bản vá, theo thứ tự:
  1. Parse YAML.
  2. **API nhận:** tạo Deployment gốc trên `kind`, rồi `kubectl patch --type strategic --dry-run=server`. Bước này bắt được lỗi đổi `selector` và lỗi sai schema. Bản vá thiếu `apiVersion`/`kind` vẫn dùng được với `kubectl patch`, đừng loại sớm.
  3. **Hết vi phạm:** chạy `kyverno apply` (đúng phiên bản trong `validate.yml`) trên manifest đã vá. Policy mục tiêu phải từ `fail` sang `pass`, và không policy nào đang `pass` chuyển thành `fail`.
  4. **Chạy được:** áp thật lên `kind`, chờ Pod Ready trong thời gian giới hạn. Ghi lý do nếu hỏng (`ImagePullBackOff`, `CreateContainerConfigError`, `CrashLoopBackOff`).
- [ ] Với `S10`–`S15` (Trivy): chỉ kiểm image tag được đề xuất có tồn tại trên registry không. Báo thành bảng riêng, không trộn với tỷ lệ trên.
- [ ] Trước khi đo, xác nhận manifest gốc: chạy `kyverno apply` trên A và C chưa vá phải ra đúng các vi phạm của `S01`–`S09`. Không khớp thì dừng và báo.
- [ ] Đối chứng cho chính script: một bản vá đúng viết tay phải qua cả 4 bước; một bản vá đổi `selector` phải trượt ở bước 2.
- [ ] Workflow riêng, chạy theo `pull_request` với path của script và bằng tay (`workflow_dispatch`); kết quả tải lên artifact. Không thêm vào `validate`, vì job này chậm và phụ thuộc registry bên ngoài.
- [ ] Lưu `patch-applicability.csv` và `summary.md` vào `docs/evidence/ai/<ngày>-patch-applicability/`: tỷ lệ qua từng bước theo phương án, tính riêng cho lượt 1 và cho cả 3 lượt, kèm lý do trượt.

**Xong khi:** có bảng số thật và link run. Kết quả thấp vẫn tính là xong.

### Bước 3 — Tổng hợp

- [ ] Giải mã hai CSV bằng `--decode-scores` với key tương ứng.
- [ ] Độ đồng thuận giữa hai lượt chấm: Cohen's κ có trọng số bậc hai cho từng tiêu chí, tỷ lệ lệch ≤ 1 điểm, danh sách mẫu lệch ≥ 2 điểm. So thêm với lượt chấm 2026-12-23.
- [ ] Báo tỷ lệ áp dụng được theo từng nguồn, ghi cạnh nhau, **không lấy trung bình và không chọn số cao nhất**:
  - Số chính: đo khách quan (PR 2), chỉ trên 9 mẫu Kyverno.
  - Số phụ: AI chấm lượt 1, lượt 2 và lượt cũ, trên 20 mẫu.
  - Mỗi số kèm n và khoảng tin cậy Wilson 95%. Ba lượt sinh của cùng một mẫu không độc lập với nhau, nên khoảng tin cậy tính theo số mẫu, không theo số bản vá.
- [ ] Liệt kê các mẫu AI chấm ≥ 4 nhưng bị API từ chối. Giữ nguyên điểm đã chấm; đây là số liệu về độ tin cậy của cách dùng AI làm giám khảo.
- [ ] Accuracy và Specificity chỉ có điểm AI chấm: ghi rõ là giới hạn.
- [ ] Cập nhật `docs/experiments/ai-rubric.md` mục 6 (gồm lỗi bảng cũ lộ nguồn) và mọi chỗ đang ghi "80%, đạt" nếu kết luận thay đổi. Không dùng các từ "chấm tay", "người chấm", "chuyên gia" cho những điểm này; sửa cả tiêu đề "chấm tay mù" trong tài liệu và script.

**Điểm dừng:** nếu PR 2 xác nhận lỗi `selector` hoặc tag `:pinned`, hỏi người dùng có làm **PR 3** không: prompt cấm sinh `selector`, rule `SC-001` không sinh tag giả, rồi chạy lại thực nghiệm thành **phiên bản 2**. Kết quả v2 báo riêng, không thay kết quả v1.

### Bước 4 — Ghi giới hạn (chỉ tài liệu)

- [ ] `compliance-engine/README.md`, mục "Hạn chế" (commit chỉ có `.md` ở thư mục này thêm `[skip ci]`):
  - Không policy Kyverno nào kiểm NetworkPolicy, dù đề cương 4.1.4 có nêu. Rule khuyến nghị đã có nhưng không có finding nào kích hoạt. NetworkPolicy của B không ảnh hưởng tới điểm.
  - Workload C đạt 40.64 Poor thay vì Fair 65–70 như đề cương dự kiến; dẫn tới phần giải thích đã có trong README.
- [ ] Không sửa file audit.

### Bước 5 — Lab 8 trên EKS

Theo số đo lab 7: dựng 42 phút gồm smoke, huỷ khoảng 30 phút, khoảng $0.424/giờ. Ước tính cả buổi 2,5–3 giờ, khoảng $1.1–1.3.

**Trước lab**
- [ ] PR 1 đã merge, image engine và Backstage mới đã có trên ECR, GitOps trỏ đúng tag.
- [ ] Build lại workload B (`ci-workload-b.yml`) để lấy bản vá CVE mới.
- [ ] `aws-up.sh --dry-run --with-backstage` xanh; người dùng xác nhận account và chi phí.

**Trong lab**
- [ ] Hồi quy: `smoke.sh` PASS; so A/B/C với 31.15 / 100 / 40.64. A dùng `nginx:latest`: lệch thì ghi digest và nguyên nhân, không sửa công thức.
- [ ] **AI Summary (PR 1):** chạy một scan toàn cụm, rồi một scan namespace sau đó. Summary vẫn phải khớp `/scores` về `scan_id`, điểm, số Critical/High; `generated_at` đúng giờ lab; `top_priorities` có finding Critical khi cụm có Critical. Làm tương tự với Remediation Plan.
- [ ] **OAuth trên EC2:** người dùng đăng nhập GitHub qua tunnel `http://localhost:7007`; chụp trang Settings có đúng user và Group.
- [ ] **Chuỗi trọn vẹn 3.3.3:** người dùng tạo service `shop-demo` từ `/create` **trên EC2** → PR → `validate` xanh → hỏi rồi merge → CI → Argo CD Synced → Pod Ready → có điểm → hiện ở trang entity. Ghi mốc giờ từng bước.
- [ ] Trên `shop-demo`: tắt `readOnlyRootFilesystem` → điểm giảm → lấy khuyến nghị rule và AI **trên giao diện** → sửa qua GitOps → điểm trở lại. Hỏi trước mỗi lần push.
- [ ] **Ảnh browser thật trên EC2:** `/compliance` (điểm cụm, A/B/C, xu hướng, AI Summary), so sánh khuyến nghị rule và AI, trang entity của `ui` và `shop-demo` (điểm, Argo CD, CI/CD), `/create`.
- [ ] **Video demo dự phòng:** người dùng quay chuỗi trên. File video không commit vào repo.

**Sau lab**
- [ ] Hỏi rồi gỡ `shop-demo`: khỏi GitOps và source trước, xoá ECR repo sau.
- [ ] `aws-down.sh`, rồi kiểm độc lập bằng CLI, lưu `independent-check.txt`.
- [ ] Che account id, IP public và token trong evidence **và trong ảnh**; chạy `scripts/check-placeholders.sh`.
- [ ] Evidence ở `docs/evidence/aws/<timestamp>-lab8/` có `README.md`.

### Bước 6 — Tài liệu

- [ ] `docs/SETUP.md` (thời gian, chi phí, lỗi mới gặp), `compliance-engine/README.md`, `backstage/README.md`, bảng trạng thái 5.4 và 5.5 trong `context/2026-11-15_testable-rebuild-progress.md`, `CLAUDE.md`, context log từng PR, `graphify update .`.

## 6. Thứ tự và rủi ro

Bước 0 → PR 1 → PR 2 → Bước 3 → Bước 4 → Lab 8 → Bước 6. Hai subagent chấm ở Bước 0, trước khi có kết quả PR 2. Lab 8 chỉ phụ thuộc PR 1; nếu cần demo sớm thì chạy lab trước, rồi quay lại PR 2 và Bước 3.

| Rủi ro | Cách xử lý |
|---|---|
| Tỷ lệ áp dụng được xuống dưới 80% | Báo đúng số, kèm nguyên nhân. "≥ 80%" trong đề cương là kỳ vọng, không phải điều kiện nghiệm thu |
| Hội đồng hỏi vì sao để AI chấm AI | Trả lời bằng số đo khách quan của PR 2 và độ đồng thuận giữa các lượt; nêu thẳng giới hạn là không có người chấm |
| `kind` bị Docker Hub giới hạn lượt tải | Tải image một lần rồi `kind load`; phân biệt lỗi mạng với lỗi của bản vá, lỗi mạng thì chạy lại |
| Pod Ready phụ thuộc image `nginx:latest` | Ghim digest đang dùng khi đo và ghi vào evidence |
| Trivy thấy CVE mới làm B hoặc `shop-demo` dưới 90 | Build lại ngay trước lab; vẫn thấp thì báo số thật |
| Trình duyệt không điều khiển được trên EC2 như lab 7 | Người dùng tự mở và chụp theo danh sách ảnh ở Bước 5; không thay bằng kiểm API |
| `aws-down.sh` bị ngắt giữa chừng như lab 7 | Chạy nền, xem lại log, mở khoá state rồi chạy lại |

## 7. Quy tắc

- Hỏi trước khi merge, push code lên `main`, xoá nhánh remote, tạo hay huỷ tài nguyên AWS, gọi Gemini thật. Một lần đồng ý chỉ dùng cho đúng việc đó.
- File `.md` và evidence commit thẳng lên `main`; code đi qua PR, mỗi PR một nhánh từ `main` mới nhất.
- Không commit secret, account id, Elastic IP hay IP public.
- Không sửa test cho xanh bằng cách bỏ kiểm tra. Test đỏ thì báo nguyên nhân.
- Không ghi đè evidence cũ. Kết quả mới vào thư mục mới.
- Số dự kiến và số đo thật luôn ghi tách nhau.
- Không sửa điểm sau khi giải mã, không chấm lại chỉ vì kết quả thấp. Mọi lượt chấm đều được giữ và báo cáo.

## 8. Mẫu báo cáo sau mỗi PR và sau lab

| Việc | Đạt / Một phần / Chưa | Bằng chứng (đường dẫn file, link run, ảnh) |
|---|---|---|

Kèm: điều đã đổi so với plan và lý do; việc chưa kiểm được; quyết định cần người dùng chốt.
