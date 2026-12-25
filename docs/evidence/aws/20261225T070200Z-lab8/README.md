# Bằng chứng Lab 8 — recommender mới, AI Summary và chuỗi `/create` trên EC2 (2026-12-25)

- **Dựng:** `06:18:32Z → 07:01:13Z` (2.587 s ≈ 43 phút, gồm smoke). Evidence `../20261225T061806Z-up/`.
- **Huỷ:** `08:29:29Z → 08:51:36Z` (1.327 s). Kiểm độc lập `08:51:48Z`: 0 tài nguyên tính tiền theo giờ. Evidence `../20261225T082929Z-down/`.
- **Chi phí:** khoảng 153 phút × $0,424/giờ ≈ **$1,08** (ước tính, chưa đối chiếu hoá đơn).
- **Môi trường:** EKS 1.35, 2 × `t3.large`, Backstage EC2 `t3.medium`, engine `3e75c20`, Backstage `f204c50`, `gemini-3.5-flash-lite`.
- **Lab dừng sớm theo ý người dùng: chưa có ảnh dashboard và ảnh đăng nhập OAuth trên EC2.**

## 1. Hồi quy

| Phạm vi | Lab 6 | Lab 7 | Lab 8 |
|---|---:|---:|---:|
| A / B / C | 31.15 / 100 / 40.64 | 31.15 / 100 / 40.64 | **31.15 / 100 / 40.64** |
| Hạ tầng | 28.75 | 28.75 | **28.75** |
| 5 service Retail Store | 16.41 | 16.41 | **16.41** (cả 5) |

`smoke.sh` 16/16 PASS, 23/23 app Argo CD Synced/Healthy (24/24 sau khi thêm `shop-demo`). Điểm cụm 20.69–21.23 qua 7 lần quét (`scores-history.json`).

Ở scan 3, `ui` là 14.82 vì Trivy chưa quét xong image đó, nên miền Supply Chain không có dữ liệu. Từ scan 6 là 16.41, `valid=true`.

## 2. AI Summary và Remediation Plan (PR #33) — đạt

Chạy scan toàn cụm (3) rồi scan namespace `retail-store` (4). Cả hai endpoint vẫn dùng **scan 3**:

| Kiểm | `/scores` | AI Summary |
|---|---|---|
| `scan_id` | 3 | 3 |
| Critical / High | 19 / 132 | `risk_level=critical`, ưu tiên 1 là `TRV-IMG-CRITICAL` |
| Thời điểm | — | `2026-12-25T07:02:14Z`, đúng giờ lab |
| Remediation Plan | 276 FAIL | 276 |

Còn một chỗ sai trong lời văn: AI ghi `CIS-3.2.1` là cấu hình của kube-apiserver, trong khi đây là control của kubelet.

## 3. Recommender dùng cấu hình thật (PR #35, #36) — đạt

- ServiceAccount của engine đọc được Deployment, **không** đọc được Secret. Log: `Collected workload context for 43 workloads`.
- Rule và AI đều dùng cổng 80 thật và digest đang chạy cho `workload-a-poor`.
- `checkout-redis`, `require-read-only-rootfs`: AI (prompt v3) **giữ nguyên PVC** `checkout-redis-data`, không còn thay bằng `emptyDir`. Chốt chặn không phải can thiệp.
- `checkout-redis`, `require-probes`: rule đề xuất ngoại lệ; AI đề xuất `tcpSocket`, không thoả policy.
- `workload-a-poor`, `require-read-only-rootfs`: bản vá AI có ký tự tab nên **YAML hỏng**, dù prompt đã cấm.

File: `recommendations/`, `recommendations-export.csv`. Đây là vài mẫu quan sát, không phải số đo tỷ lệ của prompt v3.

## 4. Chuỗi trọn vẹn từ `/create` trên EC2 (đề cương 3.3.3)

Người dùng đăng nhập GitHub bằng Chrome qua SSM tunnel và tạo `shop-demo` từ `/create`. Guest bị chặn (HTTP 403). Chưa có ảnh; bằng chứng gián tiếp là PR #37 do Scaffolder trên EC2 mở.

| Mốc | Giờ (UTC) | Tính từ merge | Nguồn |
|---|---|---:|---|
| PR #37 mở từ `/create` (8 file, đúng 3 đường dẫn) | 07:18:09 | — | GitHub |
| `validate` xanh 17/17, Kyverno 9/9 | 07:24:44 | — | run 51746191450 |
| **Merge** (`9261035`) | 07:29:05 | 0 | GitHub |
| CI build, Trivy, push, ghi tag xong | 07:31:39 | +2 m 34 s | run 51747609384 |
| Argo CD tạo app | 07:33:10 | +4 m 05 s | `shop-demo-k8s-timestamps.txt` |
| Pod Ready | 07:33:26 | +4 m 21 s | như trên |
| Đủ báo cáo Kyverno và Trivy | 07:33:52 | +4 m 47 s | như trên |
| Có điểm: **100.0 Excellent**, `valid=true` | 07:39:00 | +9 m 55 s (*) | `shop-demo-timeline.tsv` |
| Hiện trên Backstage EC2 | 07:39:12 | +10 m 07 s (*) | `backstage-shop-demo.txt` |

(*) **Chậm giả khoảng 5 phút:** script đo tìm sai nhãn Pod (`app.kubernetes.io/name`, đúng là `app`) nên chờ hết giờ rồi mới gọi scan. Dòng `TIMEOUT pod_ready` trong file là lỗi của script, không phải của Pod. Không dùng hai mốc này làm số đo hiệu năng.

## 5. Vòng khắc phục trên `shop-demo`

| Bước | Commit / scan | Điểm | Thời gian từ lúc đo |
|---|---|---:|---:|
| Ban đầu | `9261035` / 6 | 100.0 | — |
| Tắt `readOnlyRootFilesystem` | `717b4bd` / 8 | **86.54** Good | 50 s |
| Khuyến nghị | — | rule `WS-003` 0,27 ms; AI 1.420 ms, $0,0017 | 63 s |
| Bật lại | `d835c79` / 9 | **100.0** Excellent | 51 s |

Có gọi Argo CD refresh bằng tay sau mỗi lần push, nên thời gian không gồm chu kỳ chờ khoảng 3 phút của Argo CD. Khớp kết quả của `live` ở Lab 7 (100 → 86.54 → 100). File: `loop-*.json`, `loop-timeline.tsv`.
