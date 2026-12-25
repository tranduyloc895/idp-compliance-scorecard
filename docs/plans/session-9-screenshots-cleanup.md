# Buổi 9 — Ảnh dashboard trên EC2 và dọn `shop-demo` (lập 2026-12-25)

Lab 8 dừng trước khi chụp ảnh. Mọi việc khác của Buổi 8 đã xong: `docs/evidence/aws/20261225T070200Z-lab8/README.md`.

## Prompt để dán

```text
Làm buổi 9. Đọc docs/plans/session-9-screenshots-cleanup.md và làm đúng theo file đó.
Hỏi tôi trước khi: tạo hay huỷ tài nguyên AWS, merge, push code lên main, xoá ECR repo.
Cách chụp ảnh: <dùng Chrome của tôi qua Claude in Chrome / tôi tự chụp>
```

## Còn lại

1. **Ảnh trên EC2 (cần dựng lại cluster, khoảng 2 giờ, dưới $1):**
   - [ ] Settings: tên người dùng và Platform Team sau khi đăng nhập GitHub.
   - [ ] `/compliance`: điểm cụm, A/B/C, xu hướng, AI Security Assessment có `Scan #<id>` và phạm vi toàn cụm.
   - [ ] So sánh khuyến nghị rule và AI cho một vi phạm.
   - [ ] Trang `ui` và `shop-demo`: điểm, Argo CD, tab CI/CD.
   - [ ] `/create`.
   - [ ] Video demo dự phòng, nếu muốn. Không commit video.
2. **Sau khi chụp, gỡ `shop-demo`:** xoá `idp-microservices/golden/shop-demo`, `idp-gitops/golden/shop-demo`, `idp-gitops/argocd/golden-shop-demo-application.yml` qua PR, **sau đó** mới xoá ECR repo `golden/shop-demo`. Giữ lại tới lúc chụp để có trang entity 100 điểm.

## Chuẩn bị trước khi dựng, để không tốn giờ chờ

- [ ] **Chốt cách chụp trước.** Ở Lab 8, người dùng đăng nhập bằng Chrome riêng nên khung trình duyệt của agent không chụp được, và lab phải chờ khoảng 45 phút.
- [ ] Nếu dùng Chrome: cài và kết nối tiện ích Claude in Chrome, thử mở một trang trước khi chạy `aws-up`.
- [ ] Token tạo service (SSM `/idp/backstage/scaffolder-token`, tạo 2026-12-23) còn hạn.
- [ ] Build lại workload B: `gh workflow run ci-workload-b.yml --ref main`.
- [ ] `aws-up.sh --dry-run --with-backstage`.

## Trình tự gợi ý

`aws-up.sh --yes --with-backstage` (43 phút) → mở `scripts/backstage-tunnel.sh` → quét toàn cụm hai lần để có xu hướng → đăng nhập → tạo tạm một vi phạm trên `shop-demo` nếu cần ảnh so sánh (hỏi trước khi push) → chụp → trả lại → `aws-down.sh --yes` (22 phút) → kiểm độc lập → che thông tin trong ảnh.

Lệnh lấy điểm và nhãn Pod: Pod của Golden Path dùng nhãn `app=<tên>`, không phải `app.kubernetes.io/name`. API `/findings` giới hạn số dòng mỗi trang; lọc theo `workload` thay vì đặt `limit` lớn.

## Việc tuỳ chọn, không cần AWS

- Prompt v3 chưa có số đo tỷ lệ áp dụng. Muốn đo phải có tập mẫu mới và gọi Gemini; không dùng lại 25 mẫu held-out để tuyên bố cải thiện.
- AI vẫn thỉnh thoảng sinh YAML có ký tự tab. Có thể kiểm YAML ở engine và gọi lại một lần khi hỏng.
- Accuracy và Specificity chưa có điểm đáng tin.
