# Prompt mở đầu buổi "điểm số đáng tin" — mục tiêu: A/B/C phân biệt đúng, scan không mất hiệu lực vì lỗi thoáng qua

Dán nguyên văn phần dưới đây vào đoạn chat mới (Claude Code, thư mục `C:\workspace\it\project\idp-compliance-scorecard`).

---

Tiếp tục dự án IDP Compliance Scorecard. Buổi này làm cho **dữ liệu điểm đáng tin** (ưu tiên số 1 ở mục 7 của audit, trước khi mở rộng AI): sửa cách chấm miền Supply Chain để ba workload A/B/C rơi đúng nhóm, cho collector thử lại khi API server trả 429, sửa cách dashboard hiển thị scan không hợp lệ, rồi xác nhận bằng một lần lab EKS ngắn.

Mọi ràng buộc trong `docs/plans/testable-rebuild.md` và mục "Quy tắc buổi này" của `docs/plans/aws-session-3-prompt.md`, `docs/plans/backstage-session-prompt.md`, `docs/plans/backstage-session-2-prompt.md` vẫn giữ hiệu lực.

## Nắm context trước khi làm gì (bắt buộc, theo thứ tự)
1. `CLAUDE.md`.
2. `context/2026-11-15_testable-rebuild-progress.md`: mục "2026-12-07 — buổi Backstage 2" và bảng trạng thái ngay dưới nó.
3. `context/2026-12-07_backstage-ec2-first-run.md` (mục "Ghi chú / Vấn đề còn lại") và `context/2026-12-02_score-semantics-5-2-5-3.md`.
4. `docs/evidence/backstage/20261207T035224Z-eks/README.md` và `engine/scores-workloads.json` cùng thư mục: điểm thật của A/B/C.
5. `docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md` mục 5.2, 5.3, 5.5 và 7 (chỉ đọc, không sửa).
6. Code scorer: `compliance-engine/app/scorer/engine.py` (`_calculate_domain_score`), `weights.py`, `scopes.py`, `workloads.py`; test ở `compliance-engine/tests/test_scorer/`.
7. Code collector: `compliance-engine/app/collector/base.py` (`collect_result`), `kyverno.py`, `trivy.py`.
8. Ba workload: `idp-gitops/experiments/workload-{a-poor,b-excellent,c-fair}/deployment.yaml`; phép kiểm thứ hạng trong `scripts/smoke.sh` ("ranking A < C < B").
9. Chạy `git status`, `git log --oneline -10`, `gh pr list`, `gh run list --branch main --limit 5`.

Sau khi đọc xong:
- Tóm tắt cho tôi trong 5–8 dòng: trạng thái hiện tại, kế hoạch buổi này, rủi ro.
- Trình bày các phương án chấm Supply Chain (mục "Quyết định cần tôi chốt" bên dưới) kèm điểm A/B/C tính thử trên dữ liệu thật, rồi **chờ tôi chọn** trước khi sửa scorer.
- **Chưa chạy lệnh AWS nào tạo tài nguyên trước khi tôi xác nhận.**

## Trạng thái khi kết thúc buổi trước (2026-12-07)
- **Repo:** `main` sạch, không PR mở, chỉ còn nhánh `main`. PR #17, #18, #19 đã merge.
- **AWS:** chỉ còn lớp nền (kiểm CLI lúc 2026-12-07 07:08 UTC). Không có EKS, EC2, NAT, EIP, load balancer, VPC lab, EBS.
  - ECR: 5 service và `compliance-engine` tag `83ec480`; `retail-store/backstage` có `0a13468` (bản đã kiểm trên EC2) và `383d639` (cùng code, sinh ra do một commit chỉ sửa README).
  - Tham số SSM `/idp/backstage/compliance-engine-url` còn URL của load balancer đã huỷ; `aws-up.sh` ghi đè ở lần dựng sau.
- **Đã chứng minh trên AWS thật:** luồng dựng → Argo CD → scan → chấm điểm → dashboard Backstage trên EC2; `aws-down` sạch. Audit #22, #23, #24, #26 và 5.1 đạt.
- **Điểm thật, scan 5 (toàn cluster, hợp lệ):**

  | Phạm vi | Điểm | WS | SC | PC | SC: failed / tổng | SC: Critical / High |
  |---|---|---|---|---|---|---|
  | Cluster | 18.46 Poor | 7.89 | 0 | 56.39 | 4315 / 4427 | 49 / 487 |
  | `workload-a-poor` | 8.08 Poor | 15 | 0 | 0 | 27 / 28 | 0 / 1 |
  | `workload-b-excellent` | 69.23 Fair | 100 | 0 | 100 | 279 / 281 | 14 / 57 |
  | `workload-c-fair` | 34.49 Poor | 45 | 0 | 66.67 | 179 / 181 | 9 / 59 |

## Vấn đề 1: Supply Chain bằng 0 ở mọi phạm vi (đã tìm ra nguyên nhân)
- `_calculate_domain_score` tính `base = passed / total × 100`, trừ penalty 15 cho mỗi FAIL Critical và 5 cho mỗi FAIL High (trần 50), rồi kẹp về [0, 100].
- Trivy là nguồn chỉ báo lỗi (`FAILURE_ONLY_SOURCES`): mỗi CVE là một finding FAIL, không có finding PASS. "Pass" duy nhất của miền này đến từ policy Kyverno `disallow-latest-tag`.
- Hệ quả: image có vài chục CVE trở lên thì `base` gần 0 (B: 2/281 = 0,7), bất kể mức nghiêm trọng. Công thức tỉ lệ pass không phù hợp với dữ liệu lỗ hổng.
- Vấn đề thứ hai, độc lập với công thức: **image của B có nhiều CVE hơn image của A.** Ghim version cũ không làm supply chain tốt hơn.
  - A dùng `nginx:latest`: 26 CVE, tất cả ở mức `info` sau chuẩn hoá. Finding High duy nhất của miền này là policy Kyverno `disallow-latest-tag`.
  - B dùng `nginxinc/nginx-unprivileged:1.27.0`: 279 CVE, 14 Critical, 57 High.
  - C dùng `nginxinc/nginx-unprivileged:1.24.0`: 179 CVE, 9 Critical, 59 High, 29 Medium.
- **Cần kiểm thêm cách chuẩn hoá mức nghiêm trọng của Trivy:** trong dữ liệu không có finding nào ở mức `low`, còn `info` rất nhiều (A 26, B ít nhất 129, C 82). Có thể LOW hoặc UNKNOWN của Trivy đang bị đưa về `info`. Xem `compliance-engine/app/normalizer/` trước khi thiết kế công thức dựa trên mức nghiêm trọng.
- Dữ liệu thật để tính thử, không cần cluster: `docs/evidence/aws/20261207T032825Z-up/findings-workload-{a-poor,b-excellent,c-fair}-{trivy,kyverno}.json` (scan 1). File Trivy của B bị cắt ở 200 trên 279 finding (giới hạn `limit=200`); số đếm đầy đủ theo mức nghiêm trọng nằm trong `docs/evidence/backstage/20261207T035224Z-eks/engine/scores-workloads.json`.

### Quyết định cần tôi chốt (đây là phương pháp chấm điểm của khóa luận)
Trình bày ít nhất ba phương án, mỗi phương án kèm điểm A/B/C tính thử trên dữ liệu ở trên:
1. **Đổi công thức cho nguồn chỉ báo lỗi:** ví dụ trừ điểm theo mức nghiêm trọng từ 100 (có trọng số và trần), chỉ tính CVE đã có bản sửa, hoặc tính theo image thay vì theo từng CVE.
2. **Đổi image của workload:** B dùng image hiện hành, ít hoặc không có CVE Critical/High có bản sửa; C giữ image cũ có CVE; A giữ `:latest`.
3. **Cả hai.**

Với mỗi phương án nêu rõ: cần sửa file nào, có đổi contract API hay không, có làm sai các test audit 5.2 hay không, và phải giải thích thế nào trong khóa luận. Nêu khuyến nghị, nhưng tôi là người chọn. Hỏi tôi luôn ngưỡng mong đợi của A/B/C (mặc định: A < 60, C trong 60–75, B ≥ 90).

## Vấn đề 2: collector không thử lại khi API server trả 429
- Lab 2026-12-07, scan tự động 05:00 UTC: collector Kyverno nhận `429`, body `"storage is (re)initializing"`, `Retry-After: 1` khi đọc `ClusterPolicyReport`, và bỏ cuộc. Cả scan bị ghi `valid=false`, coverage 0.35.
- Log gốc: `docs/evidence/backstage/20261207T035224Z-eks/scan4-kyverno-429-engine-log.txt`.
- Cần: thử lại có giới hạn với 429 và 503, tôn trọng `Retry-After`, cho cả ba collector nếu đặt được ở `base.py`. Hết lượt thử thì giữ hành vi hiện tại (nguồn `error`, scan không hợp lệ); không được biến lỗi thành "không có finding".
- **Kiểm trước khi làm:** phiên trước đã đề xuất một session riêng cho việc này (tên `kyverno-429-retry`). Nếu đã có nhánh hoặc PR cho nó (`gh pr list --state all`, `git branch -a`), dùng lại, không làm trùng.

## Vấn đề 3: dashboard hiển thị scan không hợp lệ gây hiểu nhầm
Ảnh chụp: `docs/evidence/backstage/20261207T035224Z-eks/screenshots/00-scan4-kyverno-error-no-data.jpg`.
- Thẻ điểm cluster vẫn hiện 29/100 Poor kèm "coverage 35%" khi `valid=false`.
- Biểu đồ xu hướng vẽ scan không hợp lệ như một điểm bình thường.
- Domain Breakdown vẽ miền có `status: error` là 0, không phải "không có dữ liệu".
- Việc nhỏ đi kèm: khi trang vừa tải, plugin gửi một request `/findings?limit=200` không có `scan_id` trước khi biết scan đang hiển thị (thừa).

## Ngoài phạm vi buổi này
Nhánh AI (Gemini, audit 5.4), GitHub OAuth (#25), Golden Path chạy thật (#27), map entity sang workload cho card trên trang entity. Ghi lại nếu gặp, không sửa. Lỗi recommendation SC-002 đính YAML không khớp: chỉ sửa nếu còn thời gian và tôi đồng ý.

## Định nghĩa hoàn tất của buổi này
1. **Phương án chấm Supply Chain được tôi chốt** và ghi lại: công thức, lý do, số tính thử, trong context log và trong phần mô tả scoring của `README.md` / `CLAUDE.md`.
2. **Test với dữ liệu thật:** findings của A/B/C từ evidence được dùng làm fixture (với B, nói rõ fixture thiếu 79 finding hoặc lấy lại bản đầy đủ ở lần lab); A, C, B rơi đúng ngưỡng đã chốt; thứ hạng A < C < B giữ nguyên; toàn bộ test audit 5.2 (`tests/test_scorer/test_coverage.py`) vẫn pass. `python -m pytest tests/ -q` pass.
3. **Collector thử lại khi 429/503**, có test cho ba trường hợp: lỗi rồi thành công, lỗi tới hết lượt thử, lỗi khác không được thử lại.
4. **Dashboard:** scan không hợp lệ được hiển thị rõ là không hợp lệ ở thẻ cluster, biểu đồ xu hướng và Domain Breakdown; e2e có một fixture scan không hợp lệ.
5. **Lab EKS xác nhận:** smoke PASS; điểm A/B/C trên cluster thật rơi đúng ngưỡng đã chốt; nếu plugin có thay đổi thì mở dashboard trên EC2 bằng browser thật và chụp ảnh. Evidence trong `docs/evidence/`. `aws-down` sạch, kiểm CLI độc lập.
6. **Tài liệu:** `docs/SETUP.md` (ngưỡng và Troubleshooting nếu có lỗi mới), mô tả scoring, bảng trạng thái trong progress file, context log, `graphify update .`.

## Trình tự
1. Đọc context, tính thử các phương án Supply Chain trên dữ liệu evidence → **hỏi tôi chọn**.
2. Sửa scorer (và image workload nếu tôi chọn) trên branch; test; CI xanh.
3. Collector retry; test.
4. Plugin: hiển thị scan không hợp lệ; `yarn tsc`, e2e.
5. Trước khi merge: báo workflow nào sẽ chạy → **hỏi tôi**. Sửa `compliance-engine/**` làm `ci-compliance-engine` build image mới và commit tag vào GitOps; sửa `backstage/**` làm `CI — backstage` push image mới.
6. `aws sts get-caller-identity` → tôi xác nhận → `aws-up.sh --dry-run` → **hỏi tôi** → ghi nhật ký lệnh, commit → `aws-up.sh --yes` (thêm `--with-backstage` nếu cần kiểm dashboard; chi phí ≈ $0.35/giờ, +$0.05 với Backstage `t3.medium`).
7. Kiểm điểm A/B/C thật, lưu evidence (che account id, IP) → **hỏi tôi** → `aws-down.sh --yes` → kiểm CLI độc lập.
8. Tài liệu, bảng trạng thái, context log, `graphify update .`. Commit `.md` và evidence thẳng lên `main`.

## Rủi ro đã biết
- **Đổi công thức có thể làm lệch test 5.2 hoặc contract API** (`yarn contract:build` trong CI). Kiểm cả hai phía khi sửa.
- **Đổi image B/C cần Pod Ready thật** (audit 5.5): `nginx-unprivileged` nghe cổng 8080; kiểm probe trước khi coi là workload đối chứng.
- **trivy-operator chế độ Standalone** tranh lock cache: report của A/B/C có thể đến chậm tới 14 phút sau khi app Synced. Chưa sửa.
- **Điểm cluster chỉ có sau một scan toàn cluster.** `smoke.sh` chỉ scan `compliance-test`; CronJob scan toàn cluster ở phút 00 và 30.
- **`aws-up` từ đầu sau PR #18** (token EKS bằng exec) chưa được thử; lần trước mới chạy trên cluster có sẵn.
- **Repo đang PUBLIC:** che account id, Elastic IP và IP của tôi trước khi commit. `aws-up.sh` ghi account id vào `steps.log`, `meta.txt`, `image-digests.tsv`.

## Bài học môi trường (bổ sung buổi Backstage 2)
- Các bài học ở `docs/plans/backstage-session-2-prompt.md` vẫn đúng (AWS CLI chỉ có credentials trong WSL, viết script vào scratchpad rồi chạy file, không có Docker local).
- **Heredoc trong Bash tool bỏ một lớp backslash:** `\\r` thành ký tự CR thật, `\\\n` thành `\n`. Dùng Write/Edit để ghi file có backslash.
- **Browser tích hợp:** sau khi đổi kích thước viewport, tải lại trang rồi mới chụp; nếu không ảnh bị cắt bên phải.
- **Elastic IP của Backstage đổi mỗi lần dựng lại.** Origin HTTP trên IP không phải secure context: lỗi chỉ lộ trên EC2, e2e trên `localhost` không bắt được.
- **Commit chỉ sửa `.md` dưới `backstage/`** vẫn kích hoạt `CI — backstage` và push thêm một image.
- **Đổi image Backstage trên EC2 đang chạy:** `AWS_PROFILE=idp bash backstage/scripts/deploy.sh <tag>` (qua SSM, cần AMI chuẩn của AL2023).

## Quy tắc buổi này
- Hỏi trước khi merge, push code lên `main`, tạo hay huỷ tài nguyên AWS, hoặc đổi lớp nền.
- **Công thức chấm điểm là quyết định của tôi:** không tự chọn rồi sửa.
- `.md` và evidence commit thẳng `main`; xoá branch đã merge; không sửa file audit.
- Không commit secret, IP public hay account id.
- **Không chỉnh công thức cho tới khi ra đúng số mong muốn mà không có lý do:** mỗi hằng số trong công thức phải giải thích được. Nếu A/B/C chỉ rơi đúng ngưỡng nhờ một hằng số tuỳ ý, nói rõ với tôi.
- Không coi điểm đẹp trên fixture là xong: phải có điểm trên cluster thật.
- Luôn kết thúc buổi bằng `aws-down.sh` và kiểm CLI độc lập.

## Báo lại cuối buổi
- Bảng DoD buổi này: đạt hay chưa, kiểm chứng bằng gì, evidence ở đâu.
- Công thức đã chốt và điểm A/B/C trước và sau, trên fixture và trên cluster thật.
- Thời gian dựng và huỷ, chi phí ước tính, tài nguyên còn lại.
- Rủi ro còn lại và việc cần tôi quyết định (nhánh AI, OAuth #25, Golden Path #27, account id trong 29 file đã commit).
