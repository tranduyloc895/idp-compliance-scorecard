# Collector thử lại khi API server trả 429/503

**Ngày:** 2026-12-10
**Thành phần:** compliance-engine
**Loại:** fix

## Mô tả
Buổi "điểm số đáng tin", vấn đề 2, branch `feat/sc-image-checks`. Trước khi làm đã kiểm `gh pr list --state all` và `git branch -a`: không có nhánh hay PR `kyverno-429-retry`, nên đây không phải việc làm trùng.

**Lỗi ở lab 2026-12-07, scan 4 (CronJob 05:00 UTC):**
- API server EKS trả `429 TooManyRequests`, body `"storage is (re)initializing"`, `Retry-After: 1` khi collector Kyverno đọc `ClusterPolicyReport`.
- Collector bỏ cuộc, scan bị ghi `valid=false`, coverage 0.35.
- Log: `docs/evidence/backstage/20261207T035224Z-eks/scan4-kyverno-429-engine-log.txt`.

**Cách sửa:** `BaseCollector.collect_result()` gọi lại `_collect()` khi exception có `status` 429 hoặc 503. Thay đổi nằm ở `base.py` nên áp dụng cho cả ba collector. Các collector chỉ đọc (list/get), nên gọi lại không có tác dụng phụ.
- Tối đa 4 lần gọi: lần đầu + 3 lần thử lại (`MAX_ATTEMPTS`).
- Chờ theo `Retry-After` nếu header là số giây, trần 10 s (`MAX_RETRY_DELAY_SECONDS`). Không có header, hoặc header dạng HTTP-date: chờ 1, 2, 4 s (`BACKOFF_BASE_SECONDS` × 2^(n−1)), tổng 7 s, ngắn so với chu kỳ scan 30 phút.
- Lỗi khác (400, 401, 403 thiếu quyền, 404 CRD thiếu, 500, lỗi kết nối, JSON hỏng) báo ngay, không thử lại.
- Hết lượt thử: giữ hành vi cũ. Nguồn là `error` với thông báo `after N attempts: ...`, scan không hợp lệ. Không bao giờ biến lỗi thành "0 finding" (audit 5.2).
- `SourceResult.attempts` và `source_status[<nguồn>].attempts` trong scan cho biết nguồn cần mấy lần gọi. Đây là trường mới, thêm vào chứ không đổi trường cũ. Plugin không đọc trường này.

## Kiểm chứng
`tests/test_collector/test_retry.py` (11 test):
- 429 với `Retry-After: 1` rồi thành công: `ok`, 2 lần gọi, chờ 1 s.
- Đúng tình huống lab: ClusterPolicyReport của Kyverno trả 429 một lần rồi thành công.
- 503 tới hết lượt: `error`, 4 lần gọi, chờ 1, 2, 4 s, không có finding.
- 400/401/403/404/500 và lỗi kết nối: 1 lần gọi, không chờ.
- `retry_delay`: trần 10 s, Retry-After dạng HTTP-date, hết lượt, lỗi không tạm thời.

`python -m pytest tests/ -q`: 126 passed.

## Các file đã thay đổi
- `compliance-engine/app/collector/base.py`
- `compliance-engine/tests/test_collector/test_retry.py` (mới)

## Ghi chú / Vấn đề còn lại
- Thử lại cả `_collect()`, không thử riêng từng request. Kyverno đọc PolicyReport rồi ClusterPolicyReport; khi request thứ hai lỗi, request thứ nhất cũng được gọi lại. Chấp nhận được vì cả hai đều là lệnh đọc và dữ liệu lấy lại mới hơn.
- Chưa quan sát trên cluster thật: lỗi 429 thoáng qua không tái hiện được theo ý muốn. Ở lab, nếu gặp lỗi này thì log engine sẽ có dòng `retry 1/3`.
