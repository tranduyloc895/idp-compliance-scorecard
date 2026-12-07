# Buổi Backstage 2: lần đầu dựng EKS + EC2 Backstage với AWS thật, ba lỗi tìm được

**Ngày:** 2026-12-07
**Thành phần:** backstage, infrastructure, other (scripts)
**Loại:** fix

## Mô tả
Làm theo `docs/plans/backstage-session-2-prompt.md` (giai đoạn C). Chạy `aws-up.sh --yes --with-backstage` lần đầu với AWS thật, `TF_VAR_instance_type=t3.medium` (người dùng chốt; mặc định trong code là `t3.small`). Làm tiếp #24 (EC2 → engine) và #23 (một port 7007) từ audit.

### Kết quả dựng
- `01-network`: 19 added. `02-cluster-eks`: lần 1 lỗi (xem lỗi 1), lần 2 thêm 3 resource. `05-backstage-ec2`: 9 added ngay lần apply đầu tiên.
- 22 Argo CD Application Synced/Healthy sau khoảng 7 phút chờ. `smoke.sh` PASS 15/15, scan 1 hợp lệ, A < C < B.
- Backstage readiness 200 sau 2 phút 15 giây kể từ khi apply `05-backstage-ec2` xong (userdata chạy trọn: swap, Docker, compose, ECR login, pull image, `.env` từ SSM).
- Đường EC2 → internal Classic LB → engine hoạt động: proxy không token trả 401; có token guest, `/scores/workloads` và `/scores/infrastructure` trả 200 và trùng dữ liệu với response engine trong evidence smoke.
- Thời gian lần chạy lại (cluster đã có): preflight 27s, network 62s, eks 284s, secrets 360s, argocd_healthy 784s, backstage_ec2 844s, backstage_ready 979s, smoke xong 1395s.

### Lỗi 1: token EKS hết hạn giữa `terraform apply` (đã có bản sửa, PR #18)
- `helm_release.argocd` và `kubernetes_service_account_v1.cluster_autoscaler` báo `Unauthorized`.
- `data.aws_eks_cluster_auth` được đọc ngay đầu apply (03:09 UTC); token có hạn 15 phút. EKS mất 13m21s, node group 1m46s, cộng add-on.
- Xử lý trong buổi: chạy lại `aws-up` (apply đọc token mới), 3 added.
- Sửa gốc: provider `kubernetes` và `helm` dùng `exec` (`aws eks get-token`). `terraform plan` trên cluster đang chạy: No changes.

### Lỗi 2: `aws-up.sh` cảnh báo nhầm "Backstage proxy → engine lỗi" (PR #18)
- Script kiểm `/scores` bằng `curl -f` ở bước 5, trước khi `smoke.sh` (bước 6) chạy scan. Engine trả 404 "No cluster-wide scores available", đúng thiết kế (audit 5.3).
- Sửa: 200, hoặc 404 có nội dung đó, đều tính là tới được engine.
- Hệ quả cần ghi vào SETUP: `smoke.sh` chỉ scan namespace `compliance-test`, nên điểm cluster trên `/compliance` chỉ có sau một scan toàn cluster (nút Run Scan trên UI hoặc `POST /scans {}`).

### Lỗi 3: dashboard trắng trên EC2 do CSP `upgrade-insecure-requests` (PR #17)
- Built-in browser tải HTML 200 nhưng mọi JS/CSS lỗi `net::ERR_SSL_PROTOCOL_ERROR`.
- Backstage (helmet) gửi CSP mặc định có `upgrade-insecure-requests`; EC2 phục vụ HTTP thuần trên Elastic IP, nên trình duyệt đổi request tài nguyên sang `https://<eip>:7007`.
- Trình duyệt miễn cho `localhost`, nên job `backstage-e2e` trong CI không lộ lỗi. Đây là lý do "CI xanh" chưa đủ.
- Sửa: `backend.csp.upgrade-insecure-requests: false` trong `app-config.production.yaml`; `scripts/backstage-e2e.sh` thêm bước 3a2 fail nếu header còn directive này.

### Lỗi 4: `deploy.sh` không chạy được vì EC2 không đăng ký với SSM (PR #18)
- `backstage/scripts/deploy.sh 81c286a` báo `InvalidInstanceId: Instances not in a valid state for account`.
- Filter AMI `al2023-ami-*-x86_64` khớp cả `al2023-ami-minimal-*`, bản không có `amazon-ssm-agent`. Userdata có `|| true` nên không báo gì.
- Sửa: filter `al2023-ami-2023.*-x86_64`; userdata cài `amazon-ssm-agent` và in cảnh báo khi agent không chạy.
- EC2 được thay bằng `aws-up.sh --yes --with-backstage --skip-smoke` chạy từ nhánh của PR #18 (người dùng đồng ý): 2 added, 2 destroyed, Elastic IP giữ nguyên, 393 giây. `01-network` và `02-cluster-eks` 0/0/0, tức provider exec đã chạy một lần apply thật.

### Lỗi 5: trang trắng sau khi đăng nhập Guest, `crypto.randomUUID is not a function` (PR #19)
- Origin HTTP trên IP không phải secure context, nên trình duyệt không có `crypto.randomUUID`. Backstage gọi hàm này khi đăng ký subscription.
- Xác nhận giả thuyết bằng cách tiêm tạm một polyfill qua công cụ debug của browser, rồi sửa trong code.
- Sửa: `packages/app/src/insecureContextPolyfill.ts` (UUID v4 từ `crypto.getRandomValues`), import trước `./App`. Test e2e gỡ `randomUUID` và `subtle` trước khi app tải để giả lập origin HTTP.

### Lỗi 6: bảng findings cộng dồn mọi scan (PR #19)
- Workload A hiện 105 dòng (35 finding × 3 scan). Plugin gọi `/findings` không có `scan_id`; engine tự scan 30 phút một lần.
- Sửa: `CompliancePage.tsx` luôn gửi `scan_id` của scan đang hiển thị điểm. Test e2e yêu cầu request lọc có `scan_id=`.

### Kết quả cuối trên image `0a13468` (DoD 2)
- Mở bằng browser tích hợp, đăng nhập Guest, không tiêm gì. Scan 5 (toàn cluster, hợp lệ, tạo bằng nút Scan Now): cluster 18.46 Poor; hạ tầng 28.75; A 8.08 Poor, B 69.23 Fair, C 34.49 Poor.
- Số trên UI trùng response engine. Proxy và engine (qua `kubectl port-forward`) trả dữ liệu giống hệt cho 9 đường dẫn.
- Bấm workload A: 35 dòng, bằng số trên thẻ. Recommendation rule-based WS-001. Card trên entity `ui`. Template ở `/create`.
- Console chỉ có 503 của `/ai/summary` (không có `GEMINI_API_KEY`).

### Quan sát thêm: scan 4 mất nguồn Kyverno
- CronJob 05:00 UTC: collector Kyverno nhận `429 "storage is (re)initializing"` (`Retry-After: 1`) khi đọc `ClusterPolicyReport`, không thử lại.
- Engine ghi `valid=false`, coverage 0.35; dashboard hiện "no data" cho A/B/C. Đây là hành vi đúng của sửa đổi audit 5.2, quan sát được với lỗi thật.
- Scan kế tiếp (Scan Now, 05:15) hợp lệ.

## Các file đã thay đổi
- PR #17 (`81c286a`): `backstage/app-config.production.yaml`, `scripts/backstage-e2e.sh`.
- PR #18 (`2bbbda7`): `infrastructure/02-cluster-eks/provider.tf`, `scripts/aws-up.sh`, `infrastructure/05-backstage-ec2/main.tf`, `infrastructure/05-backstage-ec2/userdata.sh.tftpl`.
- PR #19 (`0a13468`): `backstage/packages/app/src/insecureContextPolyfill.ts`, `backstage/packages/app/src/index.tsx`, `backstage/plugins/compliance-scorecard/src/components/CompliancePage/CompliancePage.tsx`, `backstage/packages/app/e2e-tests/app.test.ts`.
- Tài liệu: `docs/SETUP.md` (mục "Backstage trên EC2", Troubleshooting), `backstage/README.md` (viết lại).
- Evidence: `docs/evidence/aws/20261207T030351Z-up/` (dry-run), `20261207T030635Z-up/` (lần 1, lỗi), `20261207T032825Z-up/` (lần 2, smoke PASS), `20261207T044419Z-up/` (thay EC2), `docs/evidence/backstage/20261207T035224Z-eks/` (ảnh chụp, response, console, network, version). Account id, Elastic IP và IP public của người dùng đã được che.
- `context/2026-11-15_testable-rebuild-progress.md`: nhật ký lệnh AWS của buổi, bảng trạng thái #22–#27 và 5.1.

## Ghi chú / Vấn đề còn lại
- `aws-up.sh` ghi account id vào `steps.log`, `meta.txt`, `image-digests.tsv`; buổi này che bằng tay trước khi commit. 29 file commit từ các buổi trước vẫn chứa account id, chờ người dùng quyết định.
- Provider exec cần aws-cli v2 trong PATH của máy chạy terraform. Đã chạy một lần apply thật trên cluster có sẵn; chưa kiểm bằng một lần `aws-up` từ đầu.
- `instance_type` mặc định `t3.small` chưa được thử; buổi này dùng `t3.medium`.
- Collector Kyverno không thử lại khi API server trả 429: một lỗi thoáng qua làm cả scan không hợp lệ.
- Dashboard với scan không hợp lệ: thẻ cluster vẫn hiện điểm kèm "coverage N%", biểu đồ xu hướng vẽ scan đó như điểm thường, Domain Breakdown vẽ miền lỗi là 0.
- Plugin gửi một request `/findings` không có `scan_id` khi trang vừa tải (thừa).
- Workload B ("excellent") đạt 69.23 Fair vì Supply Chain bằng 0 (279 CVE từ Trivy). Thang điểm A/B/C chưa khớp tên gọi; cần xem lại scorer hoặc image trước khi dùng làm số liệu.
- Recommendation SC-002 cho CVE đính kèm YAML mẫu không khớp (lỗi ở `compliance-engine/app/recommender`).
- Card trên trang entity hiện điểm toàn cluster, chưa map entity sang workload.
- GitHub OAuth (#25) và Golden Path chạy thật (#27) chưa làm.
