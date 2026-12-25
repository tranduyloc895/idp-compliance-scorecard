# Thực nghiệm bản vá phiên bản 2 (chốt trước khi đo, 2026-12-25)

Kiểm xem việc cho recommender biết spec thật của workload có làm bản vá áp được nhiều hơn không (audit 5.4). Kết quả v1: `docs/evidence/ai/20261225-patch-applicability/`. Kết quả v2 báo riêng, không thay v1.

## So sánh

| Phương án | Là gì |
|---|---|
| `rule_v1`, `ai_context_v1` | Code tại `f822b3f`, chỉ biết tên container và image |
| `rule_v2`, `ai_context_v2` | Có spec thật (cổng, selector, probe, volume, securityContext), digest đang chạy; sửa rule `SC-001`, `WS-003`, `PC-003` và prompt |

`ai_basic` không đổi nên không chạy lại. AI chạy 3 lượt mỗi mẫu với `gemini-3.5-flash-lite`, cùng cấu hình như 2026-12-22.

## Hai tập mẫu

- **`tuned` (`S01`–`S09`):** 9 mẫu nginx cũ. Đã dùng để tìm lỗi và sửa, nên kết quả ở đây **thiên lạc quan**.
- **`held_out` (`H01`–`H25`):** 4 database trong repo (redis, postgres, mariadb, dynamodb-local) × các policy chúng vi phạm. Không dùng khi sửa rule hay prompt. **Đây là tập để kết luận.**

Không sửa rule hay prompt sau khi đã thấy kết quả `held_out`. Nếu sửa, phải gọi là phiên bản 3 và cần tập mới.

## Chỉ số

Đo bằng `check_patch_applicability.py`, định nghĩa như v1:

1. **Áp dụng được:** API nhận, policy hết vi phạm, không hỏng policy khác, Pod Ready và không restart trong 60 giây. Đây là chỉ số chính, lượt 1.
2. **Bản vá hỏng:** có đề xuất YAML nhưng trượt một bước.
3. **Không đề xuất bản vá:** chỉ có hướng dẫn dạng comment. Không tính là áp dụng được.

## Hạn chế biết trước

- `require-probes` đòi `httpGet`, còn redis, postgres, mariadb không nói HTTP. Các mẫu `H06`, `H12`, `H18` nhiều khả năng không phương án nào đạt; vẫn giữ trong mẫu số.
- Volume trên `kind` có quyền ghi rộng hơn EBS, nên database chạy non-root dễ thành công hơn trên EKS.
- 4 workload vẫn là ít. Các policy của cùng một workload không hoàn toàn độc lập.
