# Prompt mở đầu buổi Backstage — mục tiêu: dashboard tuân thủ chạy được với dữ liệu thật

Dán nguyên văn phần dưới đây vào đoạn chat mới (Claude Code, thư mục `C:\workspace\it\project\idp-compliance-scorecard`).

---

Tiếp tục dự án IDP Compliance Scorecard. Buổi này làm **Backstage**: scaffold workspace (audit #22), gắn plugin `compliance-scorecard` và cho dashboard hiển thị điểm và finding thật từ compliance engine. Dashboard là một đóng góp chính trong đề cương. Lab 1–3 đã chứng minh luồng lõi trên EKS, nhưng plugin mới qua typecheck và contract-check, **chưa từng render**.

Mọi ràng buộc trong `docs/plans/testable-rebuild.md` và mục "Quy tắc buổi này" của `docs/plans/aws-session-3-prompt.md` vẫn giữ hiệu lực.

## Nắm context trước khi làm gì (bắt buộc, theo thứ tự)
1. `CLAUDE.md`.
2. `context/2026-11-15_testable-rebuild-progress.md`: mục "2026-12-04 — buổi lab 3", "Bảng DoD tổng hợp", "Bước tiếp theo".
3. `context/2026-12-04_aws-lab-3-argocd-e2e.md` và `context/2026-12-02_score-semantics-5-2-5-3.md` (contract API mới: scope, coverage, `valid`, `/scores/workloads`, `/scores/infrastructure`, `Finding.workload`).
4. `docs/PROJECT_CONTEXT_AND_SETUP_AUDIT.md`: mục 4C (#22–#27) và 5.1 (contract).
5. Hiện trạng Backstage:
   - `backstage/README.md`, `backstage/plugins/compliance-scorecard/REGISTRATION.md`, `package.json` của plugin.
   - `backstage/app-config*.yaml`, `Dockerfile`, `docker-compose.yml`, `scripts/deploy.sh`, `catalog/`, `templates/new-microservice/`.
   - `infrastructure/05-backstage-ec2/` và cờ `--with-backstage` trong `scripts/aws-up.sh`.
6. `docs/SETUP.md`: phần Backstage.
7. Code sẽ đụng: dùng `graphify query` trước khi grep (`ComplianceClient.ts`, `adapters.ts`, `ComplianceApi.ts`, component `EntityComplianceCard`/`ScoreOverview`, route `/api/v1/scores*`, `/findings*`).
8. Chạy `git status`, `git log --oneline -10`, `gh pr list --repo tranduyloc895/idp-compliance-scorecard`, `gh run list --branch main --limit 5`; kiểm `node --version`, `yarn --version` (Windows và WSL).

Sau khi đọc xong:
- Tóm tắt cho tôi trong 5–8 dòng: hiện trạng Backstage (có gì, thiếu gì, rủi ro version), kế hoạch các giai đoạn.
- **Hỏi tôi các câu "Phạm vi" ở dưới.**
- Chưa chạy lệnh AWS, chưa scaffold, chưa cài package trước khi tôi xác nhận.

## Trạng thái khi kết thúc buổi trước (lab 3, 2026-12-04)
- **Repo:** `main` = `a6a1f1c` hoặc mới hơn; không PR mở.
- **AWS:** chỉ còn lớp nền (S3 state, 6 ECR, role CI, OIDC, 6 SSM). Image engine `compliance-engine:28d3a8a`.
- **Đã đạt:** DoD 1–8 của lab 2 (bảng trong progress file). 22/22 app Synced. Vòng E2E: A từ 8.72 lên 16.79.
- **Workload A đang ở trạng thái đã sửa** (`allowPrivilegeEscalation: false`, PR #12). Revert hay không: hỏi tôi.
- **Backstage hiện có:**
  - Config, catalog (System + 5 Component, annotation `retail-store-*`), template đã đăng ký, Dockerfile, compose, Terraform EC2 t3.small.
  - Plugin `compliance-scorecard`: `adapters.ts` theo contract mới; gọi recommendation bằng **id DB**, đúng với route.
- **Backstage còn thiếu:**
  - **Chưa có `packages/app`, `packages/backend`, `package.json` gốc, `yarn.lock`.** Vì vậy Dockerfile chưa build được.
  - Plugin pin bộ cũ: React 17, MUI v4, `@backstage/core-components ^0.14`, `@backstage/cli ^0.26`. Bản Backstage mới có thể dùng React 18 và new frontend system, nên cần kiểm tương thích.
  - Node local là v20.18. Kiểm Node mà bản Backstage chọn yêu cầu.

## Phạm vi — hỏi tôi ở đầu buổi
1. **Backstage chạy ở đâu để có dashboard thật?**
   - **(Đề xuất) Local trước:** `docker compose` trên máy, gồm Backstage + compliance-engine ở fixture mode (`COLLECTOR_MODE=fixtures`, `scenario-abc`) + PostgreSQL/Redis. Không tốn AWS.
     - Sau đó, nếu còn thời gian: một buổi EKS ngắn, Backstage local nối engine trên EKS bằng `kubectl port-forward` để hiển thị dữ liệu đo thật.
   - **EC2 như thiết kế** (`aws-up --with-backstage`): t3.small 2 GB RAM gần như chắc chắn không đủ để `docker compose build` Backstage. Khi đó phải build image ở CI, push ECR (thêm repo `backstage`, tức đổi lớp nền 03-ecr), rồi EC2 chỉ pull. Tốn công hơn và tốn tiền hơn.
2. **Đăng nhập:**
   - **(Đề xuất)** `guest` provider cho môi trường lab/local.
   - GitHub OAuth (#25 sign-in resolver) để sau hoặc ghi là hạn chế.
3. **Version Backstage:**
   - **(Đề xuất)** scaffold bằng `@backstage/create-app` pin version cụ thể (ghi rõ release), rồi nâng plugin lên đúng bộ package của release đó (`backstage-cli versions:bump`).
   - Nếu new frontend system làm vỡ plugin: dùng legacy app (`createApp` + `EntityPage`), ghi lý do.
4. **Golden Path #27** (template sinh service chạy được): đề xuất **ngoài phạm vi**. Chỉ cần template hiện ở trang Create.
5. **Workload A:** revert PR #12 về Poor (đề xuất: có, trước buổi lab EKS tiếp theo) hay giữ?

## Định nghĩa hoàn tất (Definition of Done) của buổi này
1. **Workspace (#22):**
   - `backstage/` có `package.json` gốc, `packages/app`, `packages/backend`, `yarn.lock` (Yarn theo bản scaffold), pin release Backstage.
   - Lệnh `yarn tsc` và build backend/frontend chạy được trên máy hoặc WSL.
2. **Plugin gắn vào app:**
   - Có route trang tổng quan scorecard, và card trên `EntityPage` của Component.
   - Proxy backend `/api/proxy/compliance` trỏ tới `${COMPLIANCE_ENGINE_URL}/api/v1`.
   - Plugin được nâng version tương thích; contract-check vẫn pass.
3. **Chạy local có dữ liệu:**
   - `docker compose up` (hoặc `yarn start` + engine compose) → trang scorecard hiển thị:
     - điểm cluster/namespace;
     - **3 điểm workload A/B/C**;
     - điểm hạ tầng;
     - danh sách finding (lọc theo workload);
     - recommendation rule-based cho một finding.
   - Domain `missing`/`not_applicable` hiển thị đúng như adapter (không hiện 100).
   - **Kiểm bằng browser thật** (built-in browser): chụp ảnh, không có lỗi console liên quan plugin, request proxy trả 200.
4. **Catalog:** System + 5 Component hiện trong catalog; annotation `argocd/app-name` đúng. Template `new-microservice` hiện ở Create.
5. **Build:**
   - `backstage/Dockerfile` build được image (local hoặc CI).
   - CI `validate` thêm job Backstage (`yarn install --immutable`, `tsc`, build) và xanh.
   - Chưa push image nếu chưa chốt phạm vi EC2.
6. **(Tuỳ phạm vi) EKS:** Backstage hiển thị scan thật từ engine trên EKS (port-forward hoặc EC2), có evidence. Sau đó `aws-down` sạch.
7. **Evidence:** `docs/evidence/backstage/<timestamp>/`
   - Ảnh chụp trang tổng quan, EntityPage, finding, recommendation.
   - Version Backstage/Node/Yarn.
   - Response proxy mẫu.
   - Log build.
8. **Tài liệu:**
   - `docs/SETUP.md`: phần Backstage viết lại theo lệnh đã chạy thật, kèm Troubleshooting thật.
   - Progress file, context log.
   - Trạng thái #22–#26 và 5.1 sau buổi: đạt, chưa đạt, hay ghi là hạn chế.

## Trình tự
### Giai đoạn A — scaffold và gắn plugin (offline, branch `feat/backstage-workspace`)
1. Chọn và ghi release Backstage cùng yêu cầu Node.
   - Scaffold vào thư mục tạm, rồi chuyển `packages/`, `package.json`, `yarn.lock`, `.yarnrc.yml`, `backstage.json` vào `backstage/`.
   - **Giữ** các file sẵn có (`app-config*.yaml`, `catalog/`, `templates/`, `plugins/`, Dockerfile, compose); merge cấu hình thay vì ghi đè. Ghi lại file nào bị thay.
2. Đưa `plugins/compliance-scorecard` vào workspace.
   - Nâng dependency theo release; sửa API thay đổi (MUI/React) tối thiểu.
   - Đăng ký `complianceApiRef` với `ComplianceClient` qua `discoveryApi` (proxy).
3. Gắn route và card vào app; cấu hình proxy và `guest` auth trong `app-config.yaml`.
4. Typecheck, build, contract-check, `validate-local.sh`.
5. Sửa Dockerfile/compose cho đúng cấu trúc workspace thật (#22: kiểm output backend thay vì giả định `dist/index.js`).
6. Thêm job CI Backstage. CI xanh → **hỏi trước khi merge**.

### Giai đoạn B — chạy local có dữ liệu (không tốn AWS)
7. Compose engine fixture mode + PostgreSQL + Redis + Backstage; gọi `POST /api/v1/scans` để có scan.
8. Mở Backstage bằng built-in browser, đi qua các trang trong DoD 3, chụp evidence, đọc console/network.
9. Lỗi hiển thị hoặc contract: sửa trên branch, test, hỏi trước khi merge.

### Giai đoạn C — EKS (chỉ khi tôi chọn trong "Phạm vi"; ≈ $0.35/giờ)
10. Theo quy trình lab 3: `sts` → tôi xác nhận → `aws-up --dry-run` → hỏi → `aws-up --yes` (Monitor) → port-forward engine → Backstage local hiển thị scan thật → evidence → `aws-down` + kiểm CLI.

### Giai đoạn D — kết thúc
11. Cập nhật `docs/SETUP.md`, progress file, context log, `graphify update .`.
    - Tài liệu `.md` và evidence commit thẳng lên main.
    - Bảng trạng thái #22–#26 và 5.1.

## Bài học môi trường (bổ sung lab 2–3)
- Script WSL dài: viết ra file trong scratchpad bằng Write, rồi chạy `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-22.04 -- bash /mnt/c/.../<file>.sh`. Không lồng heredoc trong lệnh Bash dài (lab 3 đã lỗi quoting, commit không chạy).
- Python trên Git Bash Windows: `python -I -X utf8`; đường dẫn cho Python native dùng dạng `C:/...` (`pwd -W`).
- `node_modules` của Backstage rất lớn: cân nhắc `yarn install` trong WSL (filesystem Linux) nếu cài trên `/mnt/c` hoặc Windows quá chậm. Ghi lại lựa chọn.
- Route recommendation nhận **id DB** (`/findings/<id>/recommendation`), không nhận `finding_id`.
- `gh run watch` đôi khi báo lỗi mạng giả: kiểm lại bằng `gh run view --json status,conclusion`.

## Quy tắc buổi này
- Hỏi trước khi merge, push code lên main, tạo tài nguyên AWS, hoặc đổi lớp nền (ví dụ thêm repo ECR).
- `.md` và evidence commit thẳng main; xoá branch đã merge; không sửa file audit.
- Không commit secret (`.env`, OAuth client secret). `guest` auth chỉ dùng cho lab, ghi rõ trong SETUP.
- **Không coi "build pass" là xong:** dashboard phải được mở trong browser thật, hiển thị đúng dữ liệu A/B/C, có ảnh chụp.

## Báo lại cuối buổi
- Bảng DoD buổi này: đạt hay chưa, kiểm chứng bằng gì, evidence ở đâu.
- Version Backstage/Node/Yarn đã chọn và lý do; các thay đổi phá vỡ đã gặp.
- Ảnh/đường dẫn evidence dashboard; trạng thái #22–#26, 5.1.
- Nếu có EKS: thời gian dựng/huỷ, chi phí, tài nguyên còn lại.
- Rủi ro còn lại và việc cần tôi quyết định (EC2 hay không, OAuth, Golden Path).
