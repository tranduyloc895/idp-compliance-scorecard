# YAML diff trên dashboard, số liệu của Compliance Engine và các lỗi nhỏ trước lần dựng cuối

**Ngày:** 2026-12-31
**Thành phần:** compliance-engine, backstage, gitops, docs
**Loại:** feature, fix, docs

## Mô tả

Nhóm việc không cần AWS, rút ra khi soát quyển khóa luận. Chưa dựng cụm; phần cần cụm gom vào `docs/plans/session-10-final-run.md`.

- **YAML diff (đề cương 4.1, nội dung 6):** engine so bản vá với cấu hình workload đã lưu ở lần quét (`patch_diff.py`), trả `diff` trong cả ba API khuyến nghị. Dashboard tô màu ở tab Rule, AI và Compare. Diff không gồm env, command, args và lệnh probe vì collector cố ý không thu thập.
- **`GET /metrics`:** điểm, lần quét, trạng thái nguồn, số lần gọi Gemini, token và chi phí. Thêm ServiceMonitor và dashboard Grafana `compliance-engine`.
- **Tab Compare:** dùng chung bản lưu tạm với hai tab AI nên không gọi Gemini lại; cột Rule-based hiện ngay, trước đây trống nếu chưa mở tab Rule; phương án lỗi có thông báo. Muốn đo độ trễ thật thì thêm `?refresh=true`.
- **Scan Now:** chờ `GET /scans/{id}` báo xong rồi mới tải lại; có thông báo khi lần quét lỗi hoặc thiếu dữ liệu.
- **Tên check PASS:** "Policy passed" thay cho "Policy violation". Tên của check FAIL giữ nguyên nên prompt gửi Gemini không đổi.
- **Telegram chat id** chuyển khỏi Git: cấu hình Alertmanager thành Secret do `k8s-secrets.sh` tạo. Thiếu token hoặc chat id thì bỏ receiver telegram.
- **Luật `CIS-3.1.3`, `CIS-3.1.4`** chỉ đúng tệp kubelet của AL2023 (`config.json`), cùng nguyên nhân với PR #38.
- Viết lại README gốc và README của `platform/monitoring` theo trạng thái thật.

Công thức chấm điểm, prompt và phần thu thập dữ liệu không đổi, nên điểm A/B/C dự kiến giữ nguyên. Cần xác nhận lại ở lần dựng cuối.

## Các file đã thay đổi

- `compliance-engine/app/recommender/patch_diff.py`, `app/metrics.py`, `app/api/routes/metrics.py` (mới)
- `compliance-engine/app/api/routes/{recommendations,scan}.py`, `app/main.py`, `app/normalizer/mapper.py`, `app/recommender/{ai_recommender,rules}.py`, `app/collector/{aggregator,fixtures}.py`, `pyproject.toml`
- `compliance-engine/fixtures/generate_scenario_abc.py`, `fixtures/scenario-abc/workloads.json`
- `compliance-engine/tests/test_api/{test_metrics,test_compare_recommendations}.py`, `tests/test_recommender/test_patch_diff.py`
- `backstage/plugins/compliance-scorecard/src/**`, `backstage/packages/app/e2e-tests/app.test.ts`
- `idp-gitops/platform/monitoring/**`, `scripts/{k8s-secrets,ssm-put-secrets,engine-smoke}.sh`, `scripts/contract-check.mjs`, `scripts/secrets.env.example`
- `README.md`, `compliance-engine/README.md`, `backstage/README.md`, `docs/plans/session-10-final-run.md`

## Ghi chú / Vấn đề còn lại

- Kiểm tại máy: 277 test engine, 16 test plugin, `tsc`, contract check với phản hồi thật của engine, và mở dashboard thật với dữ liệu mẫu (engine chạy SQLite và Redis giả, câu trả lời AI giả).
- Chưa kiểm: render chart kube-prometheus-stack với `useExistingSecret` (máy không có helm, để CI), và mọi thứ trên EKS.
- Chat id cũ vẫn còn trong lịch sử Git. Không có bot token thì không dùng được, nên không viết lại lịch sử.
