# Rà soát tiến độ sau Buổi 7 và lập plan Buổi 8

**Ngày:** 2026-12-25
**Thành phần:** docs
**Loại:** docs

## Mô tả

Đối chiếu bảng tiến độ với code, evidence, audit và đề cương trên `main` `a466c2a`, rồi lập plan cho các việc kỹ thuật còn lại. Chưa sửa code, chưa chạy lệnh AWS, chưa gọi Gemini.

Phát hiện chính:

- AI Summary và Remediation Plan nhận sai đầu vào: không xếp finding theo mức độ, đếm Critical/High trong 10 finding đầu, lấy cả scan namespace, `generated_at` và `trend_prediction` do model tự điền. Nặng hơn ghi chú "đôi khi bỏ sót finding Critical" trước đây.
- Tỷ lệ AI áp dụng được 80% (16/20) do model AI chấm và chưa từng áp bản vá thật. Một số bản vá đổi `spec.selector` của Deployment, trường không sửa được; ít nhất một mẫu như vậy đang được chấm 4.
- Bảng chấm mù 2026-12-22 lộ nguồn: 18/20 bản vá rule còn dòng `# Fix Template: ... (WS-001)`.
- Rule `SC-001` luôn sinh tag `<repo>:pinned`.
- Chưa có Kyverno policy kiểm NetworkPolicy (đề cương 4.1.4, audit 5.5).
- Trên EC2 chưa có ảnh đăng nhập OAuth và ảnh dashboard với cách chấm hiện hành; `live` ở lab 7 render bằng script, không từ `/create`.

## Các file đã thay đổi

- `docs/plans/session-8-ai-hardening-lab-8.md` — plan và prompt Buổi 8 (mới)
- `context/2026-12-25_session-8-plan.md` — file này

## Ghi chú / Vấn đề còn lại

- Lỗi `selector` mới thấy khi đọc `raw_outputs.json`, chưa kiểm bằng API server; PR 2 trong plan sẽ đo.
- Viết quyển khóa luận và slide làm riêng, không nằm trong plan này.
- Người dùng chọn không chấm tay (2026-12-25): hai subagent độc lập chấm mù, số đo khách quan của PR 2 làm số chính, mọi điểm Tầng 2 phải ghi là do AI chấm.
