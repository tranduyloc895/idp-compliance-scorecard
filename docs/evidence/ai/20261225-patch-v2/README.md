# Kết quả thực nghiệm bản vá phiên bản 2 (2026-12-25)

Cách đo chốt trước ở `docs/experiments/patch-v2.md`. Bản vá thô: `raw_outputs.json` (đi cùng PR #35). Kết quả từng bản vá: `results/`.

- **Đo trên `kind`:** run [51717370620](https://github.com/tranduyloc895/idp-compliance-scorecard/actions/runs/51717370620), Kubernetes v1.35.8, Kyverno CLI 1.19.2. Mọi ca đối chứng đúng kỳ vọng, 0 lỗi hạ tầng đo.
- **Lặp lại:** `rule_v1`, `rule_v2` đo hai lần (thêm run 51715311202), 68/68 kết luận giống nhau. `ai_context_v1` trên tập `tuned` khớp 27/27 với lần đo trước.
- **AI:** `gemini-3.5-flash-lite`, 177 lượt gọi mới, 0 lỗi. Chi phí tham chiếu: v1 $1.45, v2 $1.75 cho 1.000 lượt (thực trả $0 nếu ở Free Tier). Độ trễ trung bình v1 2.397 ms, v2 2.601 ms.

## Kết quả chính — tập `held_out` (25 mẫu, lượt 1)

| Phương án | Áp dụng được | Wilson 95% | Không đề xuất bản vá | Bản vá hỏng |
|---|---:|---:|---:|---:|
| `rule_v1` | 15 (60%) | 40,7–76,6% | 0 | 10 |
| `rule_v2` | **17 (68%)** | 48,4–82,8% | 4 | **4** |
| `ai_context_v1` | 12 (48%) | 30,0–66,5% | 0 | 13 |
| `ai_context_v2` | **16 (64%)** | 44,5–79,8% | 0 | 9 |

Cả ba lượt AI: v1 36/75 (48,0%), v2 47/75 (62,7%).

## Tập `tuned` (9 mẫu, lượt 1) — thiên lạc quan vì đã dùng để sửa

| Phương án | Áp dụng được | Bản vá hỏng |
|---|---:|---:|
| `rule_v1` → `rule_v2` | 4 → 7 | 5 → 2 |
| `ai_context_v1` → `ai_context_v2` | 3 → 6 | 6 → 3 |

## Đọc kết quả thế nào

- **Hướng cải thiện nhất quán** ở cả rule và AI, cả hai tập. Nhưng mẫu nhỏ: trên `held_out`, AI cải thiện 6 mẫu và xấu đi 2 mẫu (McNemar exact p = 0,29); rule cải thiện 2, xấu đi 0 (p = 0,50). **Chưa đủ để nói cải thiện có ý nghĩa thống kê.**
- **Chưa phương án nào đạt kỳ vọng ≥ 80%** của đề cương.
- `rule_v2` và `ai_context_v2` gần như ngang nhau về áp dụng được (17 và 16). Khác biệt rõ là bản vá hỏng: 4 so với 9. Khi thiếu dữ liệu, rule dừng lại và hướng dẫn; AI vẫn luôn đưa ra một bản vá.

## Lỗi còn lại

| Nhóm | Mẫu | Ghi chú |
|---|---|---|
| Bỏ hết capability làm database không `chown` được dữ liệu | `H03`, `H09`, `H15`; `S02` | Cả rule và AI. Cần thêm lại `CHOWN`, `SETUID`, `SETGID` hoặc đổi cách chạy image |
| Probe HTTP trên dịch vụ không nói HTTP | `H06`, `H12`, `H18`, `H24` | Policy đòi `httpGet`. Rule đề xuất ngoại lệ; AI viết lại probe cũ nên vẫn vi phạm, và giải thích sai rằng probe chưa đầy đủ |
| **AI v2 thay ổ dữ liệu bằng `emptyDir`** | `H04` cả 3 lượt, `H22` 2/3 lượt | **Lỗi mới, v1 không có.** Ngữ cảnh chỉ có tên volume, không có loại, nên AI không biết `data` là PVC. API từ chối vì volume có hai loại; nếu áp bằng cách thay cả manifest thì có thể mất dữ liệu |
| AI v2 bịa tên PVC | `H16` lượt 2, 3 | Cùng nguyên nhân; Pod không được xếp lịch |
| Thiếu đường dẫn ghi được | `S09` (AI), `H16` (rule) | Rule không có thông tin riêng cho mariadb |
| Image nginx cần root | `S01` | AI đạt 1/3 lượt, rule không đạt |

Theo cách đo đã chốt, rule và prompt **không được sửa** sau khi thấy các kết quả này. Mọi sửa đổi tiếp theo là phiên bản 3 và chưa có số đo.

## Hạn chế

- 4 workload held-out, đều là database; các policy của cùng workload không hoàn toàn độc lập.
- PVC trên `kind` có quyền ghi rộng hơn EBS, nên `require-run-as-non-root` (đạt 4/4 ở mọi phương án) có thể khó hơn trên EKS.
- Chưa đo kube-bench và Trivy. Pod Ready không chứng minh dữ liệu và chức năng còn nguyên.
