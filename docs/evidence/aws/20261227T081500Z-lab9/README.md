# Bằng chứng Buổi 9 — sửa kube-bench báo sai và ảnh dashboard trên EC2 (2026-12-27)

- **Dựng:** `07:29:47Z → 08:14:55Z`, smoke PASS. Evidence `../20261227T072922Z-up/`.
- **Huỷ:** `08:33:05Z → 08:53:33Z`, kiểm độc lập `08:53:45Z`: 0 tài nguyên tính tiền theo giờ. Evidence `../20261227T083305Z-down/`.
- **Chi phí:** khoảng 84 phút × $0,424/giờ ≈ **$0,59** (ước tính, chưa đối chiếu hoá đơn).
- **Môi trường:** EKS 1.35 (`v1.35.12-eks`, Amazon Linux 2023), Backstage EC2 `t3.medium`, engine `3e75c20`, Backstage `f204c50`.

## 1. Ba check hạ tầng FAIL là báo sai

`CIS-3.2.1`, `CIS-3.2.2`, `CIS-3.2.6` FAIL ở mọi lab trước. Cấu hình thật của kubelet (`kube-bench/configz-node{1,2,3}.json`) trên cả ba node:

| Check | Yêu cầu | Giá trị thật | kube-bench cũ | kube-bench đã sửa |
|---|---|---|---|---|
| 3.2.1 | tắt anonymous auth | `anonymous.enabled=false` | FAIL | PASS |
| 3.2.2 | authorization khác `AlwaysAllow` | `Webhook` | FAIL | PASS |
| 3.2.6 | `protectKernelDefaults=true` | `true` | FAIL | PASS |

**Nguyên nhân:** kubelet của AL2023 chạy với `--config=/etc/kubernetes/kubelet/config.json`. kube-bench v0.8.0 chỉ biết `kubelet-config.json`, nên đọc nhầm `/var/lib/kubelet/kubeconfig` (thấy trong `actual_value` của `results-lab9.json`) và không tìm thấy các trường cần kiểm. Sửa ở PR #38 (`a982099`).

| Đo trên cùng một cụm | Trước (scan 3) | Sau (scan 4) |
|---|---:|---:|
| PASS / FAIL / WARN | 7 / 3 / 6 | **13 / 0 / 3** |
| Điểm hạ tầng | 28.75 Poor | **81.25 Good** |
| Điểm toàn cụm | 20.95 | **39.71** |
| A / B / C | — | 31.15 / 100 / 40.64 |
| 5 service Retail Store / `shop-demo` | — | 16.41 / 100 |

- `3.2.3`, `3.2.4`, `3.2.11` cũng đổi từ WARN sang PASS.
- Không đổi công thức chấm điểm. A/B/C và điểm service không có miền Cluster Security nên giống các lab trước.
- Miền Workload, Supply Chain và Platform của toàn cụm cũng lệch nhẹ giữa hai scan (7.42 → 7.84, 12.91 → 13.7, 57.04 → 57.93) vì báo cáo quét thay đổi. Không quy toàn bộ mức tăng điểm cụm cho bản sửa.
- **Điểm hạ tầng và điểm toàn cụm của mọi lab trước đều bị lỗi này làm thấp đi.** Evidence cũ giữ nguyên như số đã đo.

File: `scores-*-before-fix.json`, `scores-*-after-fix.json`, `kube-bench/`.

## 2. Ảnh trên EC2

Chụp qua SSM tunnel, sau khi sửa kube-bench. `A04`–`A12` cùng scan 4. Thư mục `screenshots/`.

| Ảnh | Nội dung |
|---|---|
| `A01`, `B01-settings` | Trang đăng nhập chỉ có GitHub; Settings hiện `Tran Duy Loc`, `Platform Team` |
| `A02`, `A03`, `B03-ui-cicd` | Catalog 6 service; trang `ui`: 16.41, Argo CD Synced/Healthy |
| `A04`, `A05`, `B04-trend` | Điểm cụm và 4 miền; hạ tầng, A, B, C; xu hướng, có đánh dấu scan 1 không hợp lệ |
| `A06`–`A09` | Lọc theo `workload-a-poor`; khuyến nghị rule, AI Enriched, so sánh ba phương án |
| `A10`, `A12a`, `A12b` | AI Summary của scan 4 và finding Critical cùng scan |
| `A11`, `A14` | `shop-demo`: 100.00 Excellent, Argo CD Synced/Healthy |
| `A13`, `B02-create` | Chạy template từ `/create`: hai bước xanh, liên kết PR #39 (đã đóng, không merge) |
| `A15`, `A16` | Argo CD 24/24 Synced, Healthy; Grafana của một node trong 45 phút |

Ảnh `A01` chụp bằng trình duyệt chưa đăng nhập, không thấy thanh địa chỉ. Các ảnh chỉ được cắt viền, không sửa nội dung.

## 3. Dữ liệu đi kèm ảnh

`ai-summary-scan4.json` (bản hiện trong ảnh), `ai-summary-scan5.json` (scan định kỳ sau đó), `findings-workload-a-poor.json`, `findings-critical.json`, `scores-*.json`, `scores-history.json`, `recommendations-export.csv`.
