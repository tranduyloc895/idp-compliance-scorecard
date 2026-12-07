# Prompt mở đầu buổi Backstage 2 — mục tiêu: dashboard trên EC2 hiển thị dữ liệu EKS thật

Dán nguyên văn phần dưới đây vào đoạn chat mới (Claude Code, thư mục `C:\workspace\it\project\idp-compliance-scorecard`).

---

Tiếp tục dự án IDP Compliance Scorecard. Buổi này làm **giai đoạn C và D của buổi Backstage**: dựng EKS và EC2 Backstage (`aws-up --with-backstage`), mở dashboard bằng browser thật với dữ liệu scan thật, lưu evidence, `aws-down`, rồi viết lại tài liệu.

Mọi ràng buộc trong `docs/plans/testable-rebuild.md`, mục "Quy tắc buổi này" của `docs/plans/aws-session-3-prompt.md` và của `docs/plans/backstage-session-prompt.md` vẫn giữ hiệu lực.

## Nắm context trước khi làm gì (bắt buộc, theo thứ tự)
1. `CLAUDE.md`.
2. `context/2026-11-15_testable-rebuild-progress.md`: các mục "2026-12-04 — buổi Backstage", "Kết thúc buổi Backstage 2026-12-04", "2026-12-07 — tiếp buổi Backstage", "2026-12-07 (tiếp)" và "Kết thúc phiên 2026-12-07".
3. `context/2026-12-04_backstage-workspace.md` (cả hai phần "Bổ sung 2026-12-07").
4. `docs/evidence/backstage/20261204T095027Z-ci-e2e/README.md`: kết quả dashboard với dữ liệu fixture.
5. `scripts/aws-up.sh` (hàm `backstage_preflight`, bước 5), `scripts/aws-down.sh`, `infrastructure/05-backstage-ec2/` (`main.tf`, `userdata.sh.tftpl`), `backstage/docker-compose.yml`, `backstage/scripts/deploy.sh`.
6. `docs/SETUP.md`: phần Backstage (sẽ viết lại ở giai đoạn D).
7. Chạy `git status`, `git log --oneline -10`, `gh pr list`, `gh run list --branch main --limit 5`.

Sau khi đọc xong:
- Tóm tắt cho tôi trong 5–8 dòng: trạng thái hiện tại, kế hoạch buổi này, rủi ro.
- **Chưa chạy lệnh AWS nào tạo tài nguyên trước khi tôi xác nhận.**

## Trạng thái khi kết thúc phiên trước (2026-12-07)
- **Repo:** `main` = `ed5d583` hoặc mới hơn; không PR mở; không còn nhánh nào ngoài `main`.
  - PR #14 (workspace Backstage 1.57.4 + dashboard + CI e2e), #15 (`node-gyp ^13.1.0`, bỏ `tar` 6.2.1), #16 (e2e chờ catalog nạp xong) đã merge.
- **AWS:** chỉ còn lớp nền. Không có EKS, EC2, NAT, EIP, load balancer, VPC lab hay EBS (kiểm CLI lúc 2026-12-07 02:50 UTC).
  - ECR có 7 repo. Image: 5 service và `compliance-engine` tag `83ec480`; `retail-store/backstage:db2b62c` (305 MB nén, đã qua Trivy gate).
  - Role CI `github-actions-idp-compliance-scorecard` đã có quyền push repo `backstage`.
- **Đã đạt (trong CI, dữ liệu fixture):** DoD 1–5 của buổi Backstage. `api-checks.txt` 20/20 PASS; 6 ảnh chụp.
- **Chưa đạt:** DoD 6 (EKS), DoD 8 (SETUP, README, bảng trạng thái #22–#26 và 5.1). DoD 7 mới có evidence CI.
- **`aws-up.sh --dry-run --with-backstage`** đã chạy 2026-12-07 02:36 UTC: exit 0, preflight pass, 01-network plan 19 add. Chưa plan được 02-cluster-eks và 05-backstage-ec2 (state 01 rỗng).

## Rủi ro đã biết
- **`05-backstage-ec2` chưa từng được plan hay apply với AWS thật.** Các phần mới: `userdata.sh.tftpl` (swap 2 GB, docker, ECR login, pull image, compose), `aws_eip_association`, security group mở port 7007 cho đúng một /32. Lần `aws-up --yes --with-backstage` đầu tiên có thể lỗi ở đây.
  - Nếu lỗi: đọc `/var/log/cloud-init-output.log` qua SSM Session Manager hoặc `aws ssm send-command`; sửa trên branch; hỏi trước khi merge.
- **IP public của máy chạy script đổi giữa buổi** thì port 7007 bị chặn: đặt `BACKSTAGE_ALLOWED_CIDR=<ip>/32` rồi apply lại `05-backstage-ec2`.
- **Repo đang PUBLIC:** không commit IP public của tôi hay account id vào evidence. Che trước khi commit.
- Lỗi 404 thỉnh thoảng xuất hiện trong console của e2e chưa xác định được URL; `screens/http-errors.json` sẽ ghi lại nếu gặp.
- Recommendation SC-002 cho finding CVE đính kèm YAML `disallow-latest-tag` (lỗi phía engine, ngoài phạm vi buổi này; chỉ ghi lại nếu gặp trên dữ liệu thật).

## Định nghĩa hoàn tất của buổi này
1. **EKS + EC2 dựng xong:** mọi app Argo CD Synced/Healthy, smoke PASS, Backstage readiness 200 trên `http://<eip>:7007`.
2. **Dashboard với dữ liệu thật**, mở bằng built-in browser:
   - trang `/compliance`: điểm cluster, điểm hạ tầng, 3 điểm workload A/B/C trong `compliance-test`;
   - bấm một workload thì bảng findings lọc đúng;
   - recommendation rule-based cho một finding FAIL;
   - card trên trang entity của một Component;
   - template `new-microservice` hiện ở Create.
   - Số trên UI khớp với response của engine (`/scores`, `/scores/workloads`, `/scores/infrastructure`).
   - Không có lỗi console liên quan plugin; request proxy trả 200 (trừ `/ai/*` nếu không đặt `GEMINI_API_KEY`).
3. **Evidence:** `docs/evidence/backstage/<timestamp>-eks/` gồm ảnh chụp, response proxy mẫu, version, thời gian dựng EC2, và README ngắn.
4. **`aws-down` sạch**, kiểm CLI độc lập; lớp nền còn nguyên.
5. **Tài liệu:**
   - `docs/SETUP.md`: phần Backstage viết lại theo lệnh đã chạy thật, kèm Troubleshooting thật và ghi rõ guest auth chỉ dùng cho lab.
   - `backstage/README.md` khớp workspace hiện tại.
   - Bảng trạng thái #22–#26 và 5.1 (đạt, chưa đạt, hay hạn chế) trong progress file.
   - Context log; `graphify update .`.

## Trình tự
1. `aws sts get-caller-identity` (WSL, `AWS_PROFILE=idp`) → tôi xác nhận account.
2. `aws-up.sh --dry-run --with-backstage` → tóm tắt → **hỏi tôi**.
3. Ghi nhật ký lệnh AWS vào progress file, commit → `aws-up.sh --yes --with-backstage` (chạy nền, theo dõi log). Chi phí ≈ $0.35/giờ cho EKS + NAT, cộng EC2 Backstage.
4. Kiểm bằng API trước (readiness, proxy 401 không token, proxy 200 với token guest), rồi mở browser và đi qua DoD 2. Chụp ảnh, đọc console và network.
5. Lỗi: sửa trên branch, CI xanh, **hỏi trước khi merge**; đổi image trên EC2 bằng `backstage/scripts/deploy.sh <tag>`.
6. Lưu evidence → **hỏi tôi** → `aws-down.sh` → kiểm CLI độc lập.
7. Giai đoạn D: tài liệu, bảng trạng thái, context log, `graphify update .`. Commit `.md` và evidence thẳng lên `main`.

## Bài học môi trường (bổ sung buổi Backstage 1)
- **AWS CLI, terraform, kubectl có credentials chỉ trong WSL:** `export PATH="$HOME/tools/bin:$PATH" AWS_PROFILE=idp`. AWS CLI trên Windows không có credentials.
- **Chạy terraform trực tiếp** (ngoài `scripts/lib.sh`) cần `TF_VAR_state_bucket=idp-tfstate-<account>-us-east-1` và `-backend-config="bucket=..."`.
- **Node 24 + Yarn 4 cho Backstage:** WSL `~/tools/node24/bin`; bản làm việc ở `~/work/idp-backstage` (rsync từ repo). Sau `yarn install` phải chép `yarn.lock` về repo **trước** khi rsync lại, nếu không lockfile bị ghi đè.
- **Không lồng `"$@"` hay JMESPath có backtick trong `wsl.exe -- bash -c '...'`:** viết script vào scratchpad rồi chạy file.
- **Sửa `_build-push.yml`** làm cả 5 service và engine build lại và commit tag mới vào GitOps.
- **`validate` quét Trivy report-only cho image Backstage;** gate thật chỉ chạy trong `CI — backstage` sau khi merge.
- Máy local không có Docker: mọi kiểm chứng image chạy trong CI.

## Quy tắc buổi này
- Hỏi trước khi merge, push code lên `main`, tạo hay huỷ tài nguyên AWS, hoặc đổi lớp nền.
- `.md` và evidence commit thẳng `main`; xoá branch đã merge; không sửa file audit.
- Không commit secret, IP public hay account id.
- **Không coi "CI xanh" là xong:** dashboard phải được mở trong browser thật trên EC2, hiển thị đúng dữ liệu A/B/C của EKS, có ảnh chụp.
- Luôn kết thúc buổi bằng `aws-down.sh` và kiểm CLI độc lập.

## Báo lại cuối buổi
- Bảng DoD buổi này: đạt hay chưa, kiểm chứng bằng gì, evidence ở đâu.
- Thời gian dựng và huỷ, chi phí ước tính, tài nguyên còn lại.
- Trạng thái #22–#26 và 5.1.
- Rủi ro còn lại và việc cần tôi quyết định (OAuth #25, Golden Path #27, lỗi recommendation phía engine).
