# Prompt mở đầu buổi lab 2 — mục tiêu: hoàn tất hệ thống

Dán nguyên văn phần dưới đây vào đoạn chat mới (Claude Code, thư mục `C:\workspace\it\project\idp-compliance-scorecard`).

---

Tiếp tục dự án IDP Compliance Scorecard. Mục tiêu buổi này: **hoàn tất hệ thống** theo "Định nghĩa hoàn tất" bên dưới, kết thúc bằng evidence thật trên EKS và tài liệu khớp với những gì đã chạy. Các ràng buộc và "Quyết định đã chốt" trong `docs/plans/testable-rebuild.md` vẫn giữ hiệu lực.

## Nắm context trước khi làm gì (bắt buộc, theo thứ tự)
1. `CLAUDE.md`
2. `context/2026-11-15_testable-rebuild-progress.md`: checklist, quyết định đã chốt, "Bước tiếp theo".
3. Các log của buổi trước: `context/2026-11-16_aws-lab-1-eks-first-run.md` (lần dựng đầu, 8 lỗi tìm được), `context/2026-11-30_chart-upgrades-k8s-1-35.md`, `context/2026-11-30_lab-sizing-cpu-autoscaler.md`, `context/2026-11-30_aws-down-order-clb-correction.md`.
4. `docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md` mục 5.2, 5.3, 5.4 và 7 (thứ tự ưu tiên); `docs/SETUP.md` (runbook, Troubleshooting, bảng chi phí).
5. Code sẽ sửa ở giai đoạn A: dùng `graphify query` trước khi grep (scorer, aggregator/collector, API `/scores`, plugin `adapters.ts`).
6. Chạy `git status`, `git log --oneline -10`, `gh pr list --repo tranduyloc895/idp-compliance-scorecard`, `gh run list --branch main --limit 5`.

Sau khi đọc xong, tóm tắt cho tôi trong 5–8 dòng: trạng thái hiện tại, kế hoạch các giai đoạn, và **hỏi tôi câu "Phạm vi" ở dưới**. Chưa chạy lệnh AWS nào trước khi tôi xác nhận.

## Trạng thái khi kết thúc buổi trước (2026-11-30)
- `main` = `3257e13` (PR #5 đã merge), CI `validate` xanh. Không còn PR mở.
- AWS chỉ còn **lớp nền** (account `736508008585`, us-east-1): S3 state, 6 ECR (image `f474fb2`), role CI `github-actions-idp-compliance-scorecard`, 5 SSM `/idp/...`. Không có tài nguyên tính tiền theo giờ.
- Đã sửa offline, **chưa kiểm trên cluster**: Argo CD 10.11.7 (v3.5.7), Kyverno 3.9.2, trivy-operator 0.38.1, kube-prometheus-stack 93.3.0, loki 7.6.0, promtail 6.17.1, metrics-server 3.14.0, cluster-autoscaler 9.59.0; CPU request cỡ lab (2958m / 3860m = 77%, CI chặn > 85%); `collect_diagnostics` khi aws-up timeout/smoke fail; `aws-down.sh` xoá child Application trước root.
- Lần dựng đầu (2026-11-16): hạ tầng up ~21 phút, down ~32 phút; Argo CD kẹt vì chart cũ; **chưa từng chạy `smoke.sh`**; Kyverno đã sinh PolicyViolation thật; internal CLB đã được tạo.
- Chưa xử lý: audit **5.2** (thiếu dữ liệu → 100 điểm), **5.3** (chỉ có điểm theo namespace, không tách A/B/C), **5.4** (15 rule < 20, chưa có phép đo AI), **#22** (Backstage chưa có `packages/app`, `packages/backend`), **#27** (Golden Path).

## Phạm vi — hỏi tôi ở đầu buổi
"Hoàn tất hệ thống" gồm Backstage hiển thị scorecard hay không?
- **(Đề xuất) Không gồm Backstage EC2 trong buổi này**: chốt luồng cốt lõi trên EKS + điểm A/B/C đáng tin (giai đoạn A–C). Backstage (#22) là việc scaffold workspace lớn, làm ở buổi riêng.
- **Gồm Backstage**: thêm giai đoạn D (scaffold `packages/app` + `packages/backend` với plugin, build image qua CI, `aws-up --with-backstage`). Cần đặt timebox và chấp nhận buổi lab dài hơn.

## Định nghĩa hoàn tất (Definition of Done)
1. **Điểm đáng tin (5.2):** source lỗi/không có dữ liệu → domain có trạng thái `missing`/`error` (không phải 100), scan có `coverage`; scan thiếu nguồn bắt buộc không được coi là hợp lệ. Có test cho `[]`, collector lỗi, và CRD thiếu.
2. **Điểm theo workload (5.3):** một scan `compliance-test` cho ra **3 điểm riêng** cho `workload-a-poor`, `workload-b-excellent`, `workload-c-fair`; điểm hạ tầng (kube-bench, ClusterPolicyReport) tách khỏi điểm workload; `GET /scores` cluster-wide không trả nhầm score của scan namespace. API contract và `adapters.ts`/contract-check cập nhật theo.
3. **Trên EKS:** mọi Argo CD Application Synced/Healthy; `smoke.sh` **PASS**; có PolicyReport, VulnerabilityReport, kube-bench thật.
4. **Kết quả thực nghiệm:** thứ hạng điểm thật **A < C < B** (kỳ vọng Poor / Fair / Excellent; ghi đúng con số đo được, không ép theo kỳ vọng), mỗi workload có danh sách finding theo 3 nguồn.
5. **Vòng E2E sửa lỗi (audit mục 7 bước 6):** lấy rule recommendation cho một finding của workload A → áp bản sửa qua GitOps (commit vào main) → Argo CD sync → scan lại → điểm A tăng và finding đó biến mất. Ghi scan ID trước/sau.
6. **Evidence** trong `docs/evidence/aws/`: timings up/down, version chart/app, image digest, scan ID + timestamp, scores A/B/C trước/sau, diagnostics nếu có lỗi.
7. **Tài liệu:** `docs/SETUP.md` (lệnh đã xác minh, Troubleshooting thật, thời gian dựng/huỷ, chi phí thật của buổi), progress file, context log; bảng trạng thái audit cuối buổi.
8. `aws-down.sh` chạy xong, không tài nguyên mồ côi; lớp nền còn nguyên.

Ngoài phạm vi trừ khi tôi nói khác: 5.4 (≥ 20 rule, rubric/đo AI, token/cost), #27 Golden Path, Backstage (nếu chọn phương án đề xuất).

## Trình tự
### Giai đoạn A — offline, không tốn tiền AWS (branch `fix/score-semantics`)
1. Sửa 5.2 và 5.3 trong `compliance-engine` (collector/aggregator/scorer/models/API), test trước (pytest), cập nhật fixture `scenario-abc` để có 3 điểm A/B/C, `engine-smoke` + `contract-check.mjs` kiểm thêm điểm theo workload.
2. Cập nhật plugin `adapters.ts` nếu contract đổi (tsc + contract-check). Không sửa giao diện lớn.
3. Cập nhật `smoke.sh`: kiểm 3 điểm A/B/C, thứ hạng, và in bảng điểm vào evidence.
4. `validate-local.sh` + CI xanh → mở PR → **hỏi tôi trước khi merge**. Merge thay đổi `compliance-engine/**` sẽ tự chạy `CI — compliance-engine` (build → Trivy gate → push ECR → commit tag vào main): theo dõi tới khi tag mới có trong `kustomization.yaml`. Nếu GitOps push 403, `gh run rerun --failed`.

### Giai đoạn B — dựng và kiểm trên EKS (tính tiền ≈ $0.35/giờ)
5. `aws-up.sh --dry-run` → tóm tắt (preflight, số resource, tài nguyên tốn tiền) → hỏi tôi → ghi progress file + commit → `aws-up.sh --yes` chạy nền trong WSL, theo dõi bằng Monitor (chỉ báo mốc, lỗi, thay đổi số app; không spam từng phút).
6. Chờ Argo CD. Điểm cần để ý lần này: Argo CD 3.5 với health customization của Application; Kyverno 1.19 + ClusterPolicy (deprecated); trivy-operator 0.36 sinh VulnerabilityReport (lần trước scan job Error); loki 7 / kps 93 với values cũ; cluster-autoscaler có scale không (xem `diagnostics/cluster-autoscaler.log`, `asg.json`); app `experiments` (wave 10) có lên không.
7. Lỗi phát sinh: sửa trong code/manifest trên branch `fix/aws-lab-2-*`, CI xanh, **hỏi trước khi merge vào main** (Argo CD theo dõi main). Nếu một lỗi cần > 45 phút mà cluster đang chạy: báo tôi, đề xuất aws-down rồi sửa offline.
8. `smoke.sh` PASS → vòng E2E sửa workload A (DoD 5) → scan lại → evidence.

### Giai đoạn C — kết thúc
9. `aws-down.sh` (luôn chạy, trừ khi tôi nói giữ), kiểm mồ côi, ghi thời gian huỷ. Thứ tự xoá Application mới chạy lần đầu: ghi lại thời gian từng bước.
10. Cập nhật `docs/SETUP.md`, progress file, context log, `graphify update .`; PR tài liệu/evidence → hỏi tôi trước khi merge.

## Môi trường
- Windows 11 + Git Bash. Tool Windows ở `C:\tools\*` (gh 2.62.0 đã login `tranduyloc895`, node 20.18.0, python 3.12 `C:\tools\python`, terraform/tflint chỉ dùng qua WSL).
- **Mọi lệnh terraform, aws, kubectl và `scripts/aws-*.sh`, `smoke.sh` chạy trong WSL `Ubuntu-22.04`**: tool ở `~/tools/bin` (terraform 1.11.4, tflint 0.53.0, kubectl v1.35.0, aws-cli 2.22.0); repo ở `/mnt/c/workspace/it/project/idp-compliance-scorecard`. Gọi: viết lệnh vào file script trong scratchpad rồi `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-22.04 -- bash /mnt/c/.../<file>.sh` (`wsl.exe` tự expand `$VAR`, không truyền chuỗi có `$`).
- Credential: `export AWS_PROFILE=idp` (trong WSL, region us-east-1). Đầu buổi chạy `aws sts get-caller-identity` và báo account/ARN cho tôi xác nhận. Không yêu cầu tôi dán key, không in key ra log.
- Python trên Windows in tiếng Việt lỗi cp1252 → chạy `python -I -X utf8`.
- Mạng tới GitHub đôi lúc timeout (push, `tflint --init`): thử lại 3 lần trước khi coi là lỗi.

## Quy tắc buổi này
- Luôn `--dry-run` trước, tóm tắt plan, **hỏi** trước khi chạy thật. Trước mỗi lệnh tạo tài nguyên/tốn tiền: ghi progress file (lệnh, thời điểm, chi phí ước tính) và commit.
- Hỏi trước khi: merge PR, push code/manifest/script lên `main`, `gh secret set`, chạy `build-all`, `terraform apply` ngoài `aws-up`. Push lên branch sửa lỗi thì được. Trước khi merge: kiểm workflow nào sẽ tự chạy (path filter) và báo tôi.
- **Chỉ tài liệu `.md`** (context log, progress, SETUP, plans), không đổi code/manifest/script: commit và push thẳng lên `main`, không tạo branch/PR. Evidence (`docs/evidence/**`, gồm log `.txt`) đi cùng tài liệu.
- Branch đã merge: xoá cả local và remote sau khi merge (kiểm `git cherry`/worktree trước khi xoá).
- Không destroy lớp nền. Không sửa `docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md`.
- Lỗi thật → sửa trong code/script, kiểm bằng `validate-local.sh` (+ CI nếu sửa manifest), commit nhỏ, message ghi mã audit; ghi vào Troubleshooting của `docs/SETUP.md`. Không đoán nguyên nhân khi có thể đọc log/evidence; nếu kết luận sai thì đính chính trong log.
- Không coi điểm cao là bằng chứng hệ thống chạy đúng (audit 5.2): luôn đối chiếu số finding theo nguồn.
- Sau mỗi giai đoạn: context log theo quy ước `CLAUDE.md` và `graphify update .`.
- Nếu phải dừng giữa chừng khi cluster đang chạy: `aws-down.sh --dry-run` liệt kê còn gì, báo tôi, ghi "Bước tiếp theo".

## Báo lại cuối buổi
- Bảng DoD 1–8: đạt/chưa, kiểm chứng bằng gì (máy / CI / EKS), evidence ở đâu.
- Bảng điểm A/B/C (trước và sau vòng sửa), số finding theo nguồn, scan ID.
- Thời gian dựng/huỷ, chi phí ước tính của buổi, tài nguyên còn lại trên AWS.
- Bảng trạng thái audit (#1–#27, 5.x) cập nhật; rủi ro còn lại và việc cần tôi quyết định.
