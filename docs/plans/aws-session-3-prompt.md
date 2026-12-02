# Prompt mở đầu buổi lab 3 — mục tiêu: Argo CD sạch + vòng E2E sửa workload A

Dán nguyên văn phần dưới đây vào đoạn chat mới (Claude Code, thư mục `C:\workspace\it\project\idp-compliance-scorecard`).

---

Tiếp tục dự án IDP Compliance Scorecard. Buổi này làm nốt hai DoD còn thiếu của lab 2: **DoD 3** (mọi Argo CD Application Synced/Healthy, `smoke.sh` PASS trọn) và **DoD 5** (vòng E2E sửa lỗi qua GitOps). Mọi ràng buộc trong `docs/plans/testable-rebuild.md` và `docs/plans/aws-session-2-prompt.md` (mục "Môi trường", "Quy tắc buổi này") vẫn giữ hiệu lực.

## Nắm context trước khi làm gì (bắt buộc, theo thứ tự)
1. `CLAUDE.md`.
2. `context/2026-11-15_testable-rebuild-progress.md`: mục "2026-12-02 — buổi lab 2", nhật ký lệnh AWS, "Bước tiếp theo".
3. `context/2026-12-02_aws-lab-2-eks-smoke.md` (kết quả EKS, lỗi Kyverno) và `context/2026-12-02_score-semantics-5-2-5-3.md` (scope, coverage, finding_id theo workload).
4. `docs/SETUP.md` mục 6 (Troubleshooting, nhất là các dòng Kyverno OutOfSync, finalizer PreDelete, trivy lock cache) và mục 7 (chi phí thật).
5. Evidence lab 2:
   - `docs/evidence/aws/20261202T030757Z-smoke/` (`scores-abc.md`, `result.txt`, finding theo workload × nguồn).
   - `docs/evidence/aws/20261202T033500Z-snapshot/` (Application Kyverno, CRD live kèm managedFields, log controller).
6. Code/manifest sẽ đụng: dùng `graphify query` trước khi grep (`idp-gitops/argocd/platform-kyverno-application.yml`, `idp-gitops/experiments/workload-a-poor/deployment.yaml`, `idp-gitops/platform/kyverno/tests/kyverno-test.yaml`, route `/findings/{id}/recommendation`).
7. Chạy `git status`, `git log --oneline -10`, `gh pr list --repo tranduyloc895/idp-compliance-scorecard`, `gh run list --branch main --limit 5`.

Sau khi đọc xong, tóm tắt cho tôi trong 5–8 dòng: trạng thái hiện tại, kế hoạch các giai đoạn, và **hỏi tôi câu "Phạm vi" ở dưới**. Chưa chạy lệnh AWS nào trước khi tôi xác nhận.

## Trạng thái khi kết thúc buổi trước (2026-12-02)
- `main` = `1683f07`, không PR mở. PR #7 (5.2/5.3), #8, #9 (Kyverno/Argo CD), #10 (dry-run) đã merge.
- **AWS chỉ còn lớp nền:** S3 state, 6 ECR, role CI, 5 SSM `/idp/...`. Image: `compliance-engine:e3d6445`, 5 service Retail Store `f474fb2`.
- **Lab 2 trên EKS:**
  - **Dựng:** `aws-up` mất ~22 phút tới secret; 21/22 app Synced/Healthy.
  - **Smoke:** mọi check PASS trừ "mọi app Synced".
  - **Huỷ:** `aws-down` mất 18,4 phút, không tài nguyên mồ côi. Chi phí ≈ $0.65 (~111 phút).
- **Điểm thật lab 2** (scan 3, `valid=true`) — **mốc so sánh** cho buổi này. Ghi số mới đúng như đo, không ép bằng số cũ.

  | workload | điểm | WS | SC | PC | Kyverno | Trivy CVE |
  |---|---|---|---|---|---|---|
  | A `nginx:latest` | 4.62 poor | 0 | 15 | 0 | 9 | 3 |
  | C `nginx-unprivileged:1.24.0` | 34.49 poor | 45 | 0 | 66.67 | 9 | 179 |
  | B `nginx-unprivileged:1.27.0` | 69.23 fair | 100 | 0 | 100 | 9 | 276 |

  Hạ tầng 28.75 (16 check kube-bench).
- **Lỗi còn mở:**
  - **Kyverno OutOfSync.** Đã thử `ignoreDifferences` và `kyverno-api.labels`. Controller vẫn đánh dấu 11 CRD `policies.kyverno.io` OutOfSync, trong khi `argocd app diff --core` (client-side) rỗng.
  - **trivy `Standalone`** tranh lock cache ở pod nhiều container (không chặn A/B/C).
  - Ngoài phạm vi: 5.4, #22, #27.

## Phạm vi — hỏi tôi ở đầu buổi
Nếu Kyverno vẫn OutOfSync sau khi áp bản sửa ở giai đoạn A, **timebox 30 phút** trên cluster rồi:
- **(Đề xuất) Ghi Kyverno là lỗi đã biết và làm tiếp vòng E2E.** DoD 3 ghi "chưa đạt: 1 app OutOfSync/Healthy". Lý do: lab 2 đã mất DoD 5 vì dừng sớm; app Kyverno Healthy và policy vẫn sinh report đủ.
- **Dừng và aws-down:** chỉ chọn nếu muốn DoD 3 sạch trước mọi thứ khác.

Hỏi thêm: có gồm **trivy `ClientServer`** trong giai đoạn A không? Đề xuất: không. Lỗi này không chặn A/B/C, và đổi mode trên cluster đang chạy làm tăng rủi ro.

## Định nghĩa hoàn tất (Definition of Done) của buổi này
1. **Argo CD (DoD 3 lab 2):** mọi Application Synced/Healthy, `smoke.sh` **PASS trọn**. Hoặc, theo câu trả lời "Phạm vi": Kyverno được ghi rõ là lỗi đã biết, kèm nguyên nhân đã kiểm và các cách đã thử.
2. **Vòng E2E (DoD 5 lab 2, audit mục 7 bước 6)**:
   1. Scan `compliance-test` lấy **scan ID trước**, điểm A và danh sách finding A theo nguồn.
   2. Chọn một finding Kyverno FAIL của A, lấy `GET /findings/{id}/recommendation`. Lưu response.
   3. Sửa manifest A qua GitOps: branch → CI → **hỏi trước khi merge** → main.
   4. Argo CD sync, pod mới Ready.
   5. Chờ PolicyReport cập nhật, rồi scan lại lấy **scan ID sau**.
   6. Kết quả phải là: **điểm A tăng**, và **finding đó biến mất hoặc chuyển pass** (so theo `finding_id`, ổn định qua rollout). Các workload khác không đổi.
3. **Evidence** trong `docs/evidence/aws/`:
   - Timings up/down; scan ID + timestamp trước/sau; bảng điểm A/B/C trước/sau.
   - Diff manifest A; response recommendation; image digest.
4. **Tài liệu:** `docs/SETUP.md` (Troubleshooting thật, thời gian, chi phí buổi), progress file, context log, bảng DoD tổng hợp lab 2 + lab 3.
5. `aws-down.sh` chạy xong, không tài nguyên mồ côi, lớp nền còn nguyên.

## Trình tự
### Giai đoạn A — offline, không tốn tiền AWS
1. **Kyverno** (branch `fix/kyverno-server-side-diff`): thêm annotation `argocd.argoproj.io/compare-options: ServerSideDiff=true` cho Application `platform-kyverno`, vì Argo CD khuyến nghị dùng cặp này với `ServerSideApply=true`.
   - Đọc tài liệu Argo CD 3.5 về ServerSideDiff trước. Ghi rõ cơ chế và rủi ro: dry-run apply lên API server mỗi lần so sánh.
   - Cân nhắc giữ hay bỏ `kyverno-api.labels` của PR #9; ghi lý do.
   - Phương án dự phòng (chưa áp, chỉ ghi): `Replace=true` cho CRD theo comment trong values của chart.
   - CI xanh → hỏi merge **trước** `aws-up`, để lần sync đầu đã dùng bản sửa.
2. **Chuẩn bị bản sửa workload A** (branch `exp/e2e-fix-workload-a`, **chưa merge**):
   - **Chọn finding sao cho pod vẫn Ready.** `nginx:latest` chạy root. Bật `runAsNonRoot` hoặc drop mọi capability sẽ làm nginx không chạy, nên **không chọn**. Ứng viên:
     - `disallow-privilege-escalation`: `allowPrivilegeEscalation: false`, HIGH, WS.
     - `require-resource-limits`: MEDIUM, PC.
     - Xác nhận rule thật bằng recommendation trên cluster ở giai đoạn B.
   - **Cập nhật test Kyverno.** `idp-gitops/platform/kyverno/tests/kyverno-test.yaml` đang kỳ vọng A FAIL mọi policy, nên phải sửa kỳ vọng của policy đã sửa thành `pass`. Nếu không, CI `kyverno test` sẽ đỏ.
   - Kiểm bằng CI trên branch. Chỉ merge ở giai đoạn B, **sau** khi đã có scan "trước".
3. `validate-local.sh` + CI xanh cho cả hai branch.

### Giai đoạn B — EKS (≈ $0.35/giờ)
4. **Dựng cluster:**
   1. `aws sts get-caller-identity` → tôi xác nhận.
   2. `aws-up.sh --dry-run`: từ PR #10, sau aws-down phải exit 0 và bỏ qua 02 kèm cảnh báo.
   3. Tóm tắt → hỏi → ghi progress + commit.
   4. `aws-up.sh --yes` chạy nền trong WSL, theo dõi bằng Monitor: chỉ báo mốc, lỗi, thay đổi số app.
5. **Argo CD:**
   - Kiểm `platform-kyverno`. Nếu OutOfSync, xem diff thật của controller trước khi thử cách khác: `argocd app diff --core` trong pod `argocd-application-controller-0`, so với `.status.resources[]`.
   - Timebox theo câu trả lời "Phạm vi".
   - Nếu `aws-up` timeout trong lúc chờ app thì chạy `smoke.sh` riêng.
6. `smoke.sh` → ghi `scores-abc.md` làm **mốc trước**.
7. **Vòng E2E:**
   1. Lấy recommendation cho finding đã chọn.
   2. Hỏi merge `exp/e2e-fix-workload-a`.
   3. Chờ Argo CD sync và pod Ready.
   4. Chờ PolicyReport của A có kết quả mới (kiểm timestamp).
   5. Chạy kube-bench job + scan lại bằng `smoke.sh` hoặc API.
   6. So `finding_id` và điểm trước/sau. Ghi scan ID trước/sau.
8. Lỗi phát sinh: sửa trên branch `fix/aws-lab-3-*`, CI xanh, **hỏi trước khi merge**. Một lỗi quá 45 phút: báo tôi.

### Giai đoạn C — kết thúc
9. `aws-down.sh` (luôn chạy, trừ khi tôi nói giữ), kiểm tài nguyên mồ côi bằng CLI, ghi thời gian huỷ.
10. Cập nhật `docs/SETUP.md`, progress file, context log, `graphify update .`. Tài liệu `.md` và evidence commit thẳng lên main.
11. Cân nhắc **hoàn tác bản sửa A** (revert về Poor) để giữ đối chứng cho các lần thực nghiệm sau. Hỏi tôi trước.

## Bài học môi trường từ lab 2 (bổ sung cho mục "Môi trường" của lab 2)
- **Gọi script WSL:** heredoc lồng trong lệnh Bash dài hay lỗi quoting (`unexpected EOF`). Viết script ra file trong scratchpad bằng Write rồi chạy `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-22.04 -- bash /mnt/c/.../<file>.sh`.
- **Python trên Git Bash Windows:** không có `python3`, dùng `python -I -X utf8`. Truyền đường dẫn cho Python native thì dùng dạng `C:/...` (`pwd -W`), không dùng `/c/...`.
- **Tham số dạng `/api/...`:** bị MSYS đổi thành đường dẫn Windows nếu không đặt `MSYS_NO_PATHCONV=1`.
- **`gh run watch`** đôi khi báo lỗi mạng giả: kiểm lại bằng `gh run view --json status,conclusion`.
- **Diff thật của một Application:** `kubectl -n argocd exec argocd-application-controller-0 -- argocd app diff <app> --core --app-namespace argocd`. Lệnh này là client-side diff, có thể khác kết quả của controller khi app dùng `ServerSideApply`.
- **Rendered manifest của CI:** `gh run download <run> -n rendered-manifests` để kiểm chart đã render (ví dụ label CRD) trước khi merge.

## Quy tắc buổi này
- Giữ nguyên "Quy tắc buổi này" của `docs/plans/aws-session-2-prompt.md`: dry-run trước; hỏi trước khi merge, push code/manifest lên main hay tạo tài nguyên; `.md` commit thẳng main; xoá branch đã merge; không destroy lớp nền; không sửa audit.
- **Bản sửa workload A là thay đổi manifest thực nghiệm:** branch + CI + hỏi merge, như code.
- **Không coi điểm tăng là đủ:** phải đối chiếu `finding_id` trước/sau, số finding theo nguồn, và scan `valid=true` ở cả hai lần.

## Báo lại cuối buổi
- Bảng DoD tổng hợp lab 2 + lab 3 (8 mục của lab 2): đạt/chưa, kiểm chứng bằng gì, evidence ở đâu.
- Bảng điểm A/B/C trước/sau vòng sửa, số finding theo nguồn, scan ID + timestamp, `finding_id` đã sửa.
- Thời gian dựng/huỷ, chi phí ước tính buổi, tài nguyên còn trên AWS.
- Trạng thái Kyverno (nguyên nhân cuối cùng, cách sửa hoặc lỗi đã biết), rủi ro còn lại, việc cần tôi quyết định.
