# Buổi 9 — Ảnh dashboard trên EC2 và dọn `shop-demo` (lập 2026-12-25)

**Trạng thái 2026-12-27: đã làm xong toàn bộ.** Kết quả: `docs/evidence/aws/20261227T081500Z-lab9/README.md`, PR #38, PR #40.

Lab 8 dừng trước khi chụp ảnh. Mọi việc khác của Buổi 8 đã xong: `docs/evidence/aws/20261225T070200Z-lab8/README.md`.

## Prompt để dán

```text
Làm buổi 9. Đọc docs/plans/session-9-screenshots-cleanup.md và làm đúng theo file đó.
Hỏi tôi trước khi: tạo hay huỷ tài nguyên AWS, merge, push code lên main, xoá ECR repo.
Cách chụp ảnh: <dùng Chrome của tôi qua Claude in Chrome / tôi tự chụp>
```

## Còn lại

1. **Kiểm ba mục kube-bench đang FAIL, làm đầu tiên khi có cluster (bị bỏ sót ở Lab 8):** `CIS-3.2.1`, `CIS-3.2.2`, `CIS-3.2.6`.
   - [ ] Với từng node: `kubectl get --raw "/api/v1/nodes/<node>/proxy/configz"`, lưu vào evidence.
   - [ ] Nếu `authentication.anonymous.enabled=false` và `authorization.mode=Webhook` thì kube-bench báo sai cho hai mục đầu. Khả năng cần kiểm: kube-bench v0.8.0 (`eks-1.2.0`) không tìm thấy file cấu hình kubelet của AL2023.
   - Đã tra offline 2026-12-27: `cfg/config.yaml` của kube-bench v0.8.0 tìm `/etc/kubernetes/kubelet/kubelet-config.json`, **không có** `/etc/kubernetes/kubelet/config.json` là đường dẫn dự kiến của AL2023 (cần xác nhận trên node, ví dụ bằng tham số `--config` của tiến trình kubelet). Cả ba check đều `set: true`, nên không đọc được file thì FAIL.
   - Số dự kiến, chưa đo: hiện 7 pass / 16 → 43,75 − 3 High × 5 = 28,75. Nếu cả ba thật ra đạt thì 10/16 = **62,5 (Fair)**. `CIS-3.2.6` phải xem riêng `protectKernelDefaults` trong `configz`.
   - Ảnh hưởng: điểm hạ tầng 28.75 và điểm toàn cụm. **Không** ảnh hưởng A/B/C và điểm service, vì chúng không có miền Cluster Security.
   - Không sửa kube-bench hay công thức trước khi có số `configz`. Nếu đúng là báo sai, báo người dùng chọn: ghi là giới hạn, hoặc sửa rồi đo lại.
2. **Ảnh trên EC2 (dựng lại cluster, khoảng 2 giờ, dưới $1).** Danh sách đầy đủ 16 ảnh `A01`–`A16`, kèm thứ tự ưu tiên, ở `C:\workspace\it\project\khoa-luan-idp\danh-sach-anh-can-chup.md` (ngoài repo).
   - `A13` (trang chạy template) cần chạy lại `/create`: lịch sử Scaffolder mất khi huỷ EC2. Tạo một tên khác, chụp, rồi đóng PR mà không merge.
   - `A07`–`A09`, `A12`: cụm luôn có sẵn finding FAIL của `workload-a-poor`, không cần push thêm vi phạm nào.
   - `A15`, `A16` (Argo CD, Grafana) cần port-forward riêng.
   - [ ] Video demo dự phòng, nếu muốn. Không commit video.
3. **Sau khi chụp, gỡ `shop-demo`:** xoá `idp-microservices/golden/shop-demo`, `idp-gitops/golden/shop-demo`, `idp-gitops/argocd/golden-shop-demo-application.yml` qua PR, **sau đó** mới xoá ECR repo `golden/shop-demo`. Giữ lại tới lúc chụp để có trang entity 100 điểm.

## Chuẩn bị trước khi dựng, để không tốn giờ chờ

- [ ] **Chốt cách chụp trước.** Ở Lab 8, người dùng đăng nhập bằng Chrome riêng nên khung trình duyệt của agent không chụp được, và lab phải chờ khoảng 45 phút.
- [ ] Nếu dùng Chrome: tiện ích Claude in Chrome đã kết nối lúc kiểm 2026-12-27; kiểm lại trước khi chạy `aws-up`.
- [ ] Token tạo service (SSM `/idp/backstage/scaffolder-token`, tạo 2026-12-23) còn hạn.
- [ ] Build lại workload B: `gh workflow run ci-workload-b.yml --ref main`.
- [ ] `aws-up.sh --dry-run --with-backstage`.

## Trình tự gợi ý

`aws-up.sh --yes --with-backstage` (43 phút) → đọc `configz` → mở `scripts/backstage-tunnel.sh` → quét toàn cụm hai lần để có xu hướng → đăng nhập → chụp → `aws-down.sh --yes` (22 phút) → kiểm độc lập → che thông tin trong ảnh.

Lệnh lấy điểm và nhãn Pod: Pod của Golden Path dùng nhãn `app=<tên>`, không phải `app.kubernetes.io/name`. API `/findings` giới hạn số dòng mỗi trang; lọc theo `workload` thay vì đặt `limit` lớn.

## Việc tuỳ chọn, không cần AWS

- Prompt v3 chưa có số đo tỷ lệ áp dụng. Muốn đo phải có tập mẫu mới và gọi Gemini; không dùng lại 25 mẫu held-out để tuyên bố cải thiện.
- AI vẫn thỉnh thoảng sinh YAML có ký tự tab. Có thể kiểm YAML ở engine và gọi lại một lần khi hỏng.
- Accuracy và Specificity chưa có điểm đáng tin.
