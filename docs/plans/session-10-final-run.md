# Buổi 10: lần dựng cụm cuối, chốt hệ thống kỹ thuật (lập 2026-12-31)

Chỉ dựng cụm **một lần**, khi mọi thay đổi kỹ thuật đã merge. Ước tính khoảng 2 giờ, dưới 1 USD. Người dùng quyết định thời điểm dựng.

## Trước khi dựng

- [ ] Mọi PR kỹ thuật đã merge, CI xanh, image mới của `compliance-engine` và `backstage` có trên ECR.
- [ ] Build lại workload B: `gh workflow run ci-workload-b.yml --ref main`.
- [ ] Muốn thử cảnh báo Telegram: đặt `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` trong `scripts/secrets.env`, chạy `scripts/ssm-put-secrets.sh`.
- [ ] Token tạo service (`/idp/backstage/scaffolder-token`) còn hạn.
- [ ] Quyết định trước: ai chụp ảnh, có quay video demo dự phòng hay không.
- [ ] `aws-up.sh --dry-run --with-backstage`.

## Kiểm trên cụm

| # | Việc | Đạt khi |
|---|---|---|
| 1 | Hồi quy điểm | A 31,15; B 100; C 40,64; hạ tầng 81,25; Retail Store 16,41; `smoke.sh` 16/16. Lệch thì dừng, tìm nguyên nhân trước khi chụp ảnh |
| 2 | YAML diff | Tab Rule, AI Enriched và Compare của workload A hiện diff đúng với `kubectl get deploy -o yaml` |
| 3 | Số liệu engine | Prometheus target `compliance-engine` UP, **một** target cho mỗi Pod; dashboard "Compliance Engine" có dữ liệu |
| 4 | Loki | Dashboard "Logs / App" trả log của `compliance-engine` |
| 5 | Cảnh báo | Tạo tải cho UI tới khi `UIHighCPULoad` FIRING; có Telegram thì lưu ảnh tin nhắn, không thì ảnh trang Alertmanager |
| 6 | Alertmanager | Pod Ready với Secret `alertmanager-config` |
| 7 | Tab Compare | Mở lần hai không tăng `compliance_ai_requests_total` |

## Chụp lại ảnh cho quyển

Đặt zoom trình duyệt **175–200%** để chữ đọc được khi in. Che địa chỉ IP và account id.

- Điểm toàn cụm và bốn miền; hạ tầng, A, B, C; danh sách vi phạm của A (có "Policy passed").
- Khuyến nghị theo luật, AI Enriched, Compare, đều có YAML diff.
- AI Summary; trang service UI; catalog; chạy template; Argo CD.
- Grafana: dashboard node, "Compliance Engine", "Logs / App"; cảnh báo đang FIRING.

## Sau khi xong

- [ ] `aws-down.sh --yes`, kiểm độc lập không còn tài nguyên tính tiền theo giờ.
- [ ] Lưu evidence, cập nhật quyển: mục 3.8, 3.9, 3.10, 4.8, 5.2.
