# Evidence: Backstage trên EC2 với dữ liệu EKS thật (2026-12-07)

Buổi Backstage 2, giai đoạn C. Dashboard được mở bằng browser tích hợp của Claude desktop app (Chromium) tại `http://<backstage-eip>:7007`, đăng nhập Guest, trên image `retail-store/backstage:0a13468`. Không tiêm script hay sửa dữ liệu trong trang khi chụp các ảnh 01–05.

Account id, Elastic IP và IP của người chạy đã được che (`<account-id>`, `<backstage-eip>`, `<ip>`).

## Kết quả

| Kiểm tra (DoD 2) | Kết quả | Bằng chứng |
|---|---|---|
| `/compliance` hiện điểm cluster | 18/100 Poor (engine: 18.46), 49 Critical, 564 High, 4472 Failed, 326 Passed | `screenshots/01`, `engine/scores.json` |
| Bốn miền | CS 28.8, WS 7.9, SC 0, PC 56.4 (engine: 28.75, 7.89, 0.0, 56.39) | `screenshots/01` |
| Điểm hạ tầng | 28.75 Poor, 3 failed / 16 | `engine/scores-infrastructure.json` |
| Điểm workload A/B/C trong `compliance-test` | A 8.08 Poor (33/35), B 69.23 Fair (279/288), C 34.49 Poor (182/188) | `engine/scores-workloads.json` |
| Bấm workload lọc đúng finding | `workload-a-poor`: 35 dòng, 33 FAIL + 2 PASS, 9 Kyverno + 26 Trivy; bằng số trên thẻ và `data.total` của engine | `screenshots/02`, `engine/findings-workload-a.json` |
| Recommendation rule-based cho finding FAIL | `require-run-as-non-root` → rule WS-001, có cách sửa và YAML | `screenshots/03`, `proxy/recommendation-finding-14568.json` |
| Card trên trang entity Component | `ui`: 18/100 Poor, cùng số với `/scores` | `screenshots/04` |
| Template ở Create | "Create a New Microservice" (`new-microservice`) | `screenshots/05` |
| Số trên UI khớp engine | Proxy và engine trả dữ liệu giống hệt cho 9 đường dẫn, cùng scan 5 | `api-checks.txt` |
| Console | Chỉ có lỗi 503 của `/ai/summary` | `browser-console.txt` |
| Request proxy | 200 (POST `/scans` 202), trừ `/ai/summary` 503 | `browser-network.txt` |

Điểm hiển thị là của **scan 5** (toàn cluster, 05:15:34 UTC, hợp lệ, coverage 1.0, cả ba nguồn `ok`), tạo bằng nút **Scan Now** trên dashboard.

Điểm thấp không phải lỗi hiển thị. Supply Chain bằng 0 ở mọi phạm vi vì Trivy báo rất nhiều CVE; workload B ("excellent") vì vậy chỉ đạt Fair dù Workload Security và Platform Config đều 100. Đây là hành vi của scorer, cần xem lại trước khi dùng A/B/C làm số liệu khóa luận.

## Scan 4 không hợp lệ (ảnh 00)

Scan tự động lúc 05:00:03 UTC (CronJob) mất nguồn Kyverno: API server trả `429 Too Many Requests`, `"storage is (re)initializing"`, `Retry-After: 1` khi collector đọc `ClusterPolicyReport`. Collector không thử lại. Xem `scan4-kyverno-429-engine-log.txt`.

Engine đánh dấu scan này `valid=false`, `coverage=0.35`, và dashboard hiện "no data" cho A/B/C thay vì điểm (ảnh 00). Đây là hành vi mong muốn của sửa đổi audit 5.2: nguồn lỗi không sinh ra điểm cao. Hai điểm còn lại cần biết:

- Thẻ điểm cluster vẫn hiện 29/100 kèm "coverage 35%" cho scan không hợp lệ, và biểu đồ xu hướng vẽ scan đó như một điểm bình thường.
- Biểu đồ Domain Breakdown vẽ miền lỗi là 0, không phải "—".

Ảnh 00 chụp khi trang được thu nhỏ bằng CSS transform để vừa khung chụp của công cụ; nội dung và dữ liệu không đổi. Các ảnh 01–05 chụp sau khi tải lại trang, không có chỉnh sửa nào.

## File

| File | Nội dung |
|---|---|
| `screenshots/00..05-*.jpg` | Ảnh chụp từ browser tích hợp, viewport 1440×900 |
| `api-checks.txt` | Readiness 200, proxy không token 401, so sánh proxy với engine, catalog |
| `engine/*.json` | Response lấy thẳng từ engine qua `kubectl port-forward svc/compliance-engine` |
| `proxy/*.json` | Cùng đường dẫn, gọi qua proxy Backstage với token guest |
| `browser-network.txt`, `browser-console.txt` | Request và console của phiên browser |
| `scan4-kyverno-429-engine-log.txt` | Log engine của scan 4 |
| `versions.txt` | Backstage, image, AMI, instance type, Kubernetes, engine, Kyverno, Trivy |
| `readiness.json` | `GET /.backstage/health/v1/readiness` |

## Thời gian dựng EC2

- Lần dựng đầu (trong `aws-up`, lần chạy 2): Backstage readiness 200 sau 2 phút 15 giây kể từ khi `terraform apply` của `05-backstage-ec2` xong.
- Lần thay EC2 (AMI chuẩn, PR #18): cả lần chạy `aws-up --with-backstage --skip-smoke` mất 393 giây; readiness 200 cũng sau khoảng 2 phút 15 giây.
- Đổi image bằng `deploy.sh 0a13468` qua SSM: readiness 200 sau 3 giây kể từ khi lệnh trả về.

Chi tiết lệnh và mốc thời gian: `context/2026-11-15_testable-rebuild-progress.md`, `docs/evidence/aws/20261207T*-up/`.

## Lỗi chỉ lộ ra trên EC2

Ba lỗi làm dashboard không dùng được và không lỗi nào bị CI bắt, vì `localhost` là secure context:

1. CSP `upgrade-insecure-requests` làm mọi JS/CSS bị tải qua HTTPS (PR #17).
2. `crypto.randomUUID` không tồn tại trên origin HTTP, trang trắng sau khi đăng nhập Guest (PR #19).
3. Bảng findings gộp finding của mọi scan vì request thiếu `scan_id` (PR #19).

Nguyên nhân và cách xử lý: bảng Troubleshooting của `docs/SETUP.md`.
