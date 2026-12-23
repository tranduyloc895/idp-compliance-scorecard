# Tổng hợp điểm Rubric Tầng 2 (Sau khi giải mã bảng mù)

> **Minh bạch phương pháp đánh giá Tầng 2 (2026-12-23):** Điểm Tầng 2 trên 60 mục lượt 1 (`blind_scores_filled.csv`) **do model AI chấm, chưa có người chấm tay**, theo quy trình **Blinded Cross-Model Anchored Rubric Judge** (mô hình đánh giá độc lập đọc duy nhất `blind_sheet.md` đã ẩn nguồn/xáo trộn ngẫu nhiên và neo thang 1–5 trong `docs/experiments/ai-rubric.md`, **không mở `blind_key.json`** trước khi lưu file chấm; giải mã hậu kiểm bằng `run_ai_rubric.py --decode-scores`). Tác giả cần tự chấm/kiểm tra chéo và có thể ghi đè bất kỳ dòng nào trong `blind_scores_filled.csv` rồi chạy lại `--decode-scores` trước khi bảo vệ khóa luận.

## 1. Bảng tổng hợp 20 mẫu (18 in-rule + 2 unseen)

| Phương án | Số mẫu | Accuracy (1–5) | Applicability (1–5) | Tỷ lệ áp dụng được (≥ 4) | Specificity (1–5) | Trung bình chung |
|---|---:|---:|---:|---:|---:|---:|
| `ai_basic` | 20 | 3.55 | 2.95 | **10.0%** (2/20) | 2.70 | **3.07** |
| `ai_context_enriched` | 20 | **4.15** | **3.90** | **80.0%** (16/20 — đạt ≥ 80%) | **4.35** | **4.13** |
| `rule_based` | 20 | **4.60** | **4.10** | **90.0%** (18/20; 0/2 unseen) | 4.25 | **4.32** |

## 2. Phân tách 18 mẫu trong tập luật vs 2 mẫu ngoài tập luật (`S19`, `S20`)

- **18 mẫu trong tập luật (`S01`–`S18`):**
  - `rule_based` đạt độ chính xác cao nhất, 0 lỗi cú pháp YAML, 0 ảo giác tag/selector, có đủ cảnh báo sysctl tiên quyết cho EKS `CIS-3.2.6`, độ trễ trung bình **0.49 ms**, chi phí **\$0.00 / 1,000 lượt**.
  - `ai_context_enriched` vượt `ai_basic` rõ rệt (+70 điểm % ở Applicability ≥ 4, +1.65 ở Specificity) nhờ nhận đúng `raw_metadata` (tên Deployment, container `app`, image, danh sách CVE và EKS AL2023 `NodeConfig`). Các điểm trừ thật ghi nhận được: 1 lỗi tab YAML ở `S06` (đã vá prompt nhắc 2 dấu cách), 1 lệch `selector.matchLabels` ở `S07`, 1 ghép nhầm phiên bản gói `libc6` thành tag Docker ở `S13`, và 1 tag giả `-rXX` ở `S15`.
- **2 mẫu ngoài tập luật (`S19` `disallow-host-namespaces`, `S20` `CIS-5.4.1`):**
  - `rule_based`: không phủ được (0/2, điểm 1.0/1.0/1.0).
  - `ai_context_enriched`: đạt **5.00 Accuracy / 4.50 Applicability / 5.00 Specificity** (2/2 = **100%** áp dụng được ≥ 4), chứng minh rõ ưu thế của kiến trúc **Hybrid (Rule-based ưu tiên + AI Context-Enriched dự phòng & phân tích ngữ cảnh sâu)**.
