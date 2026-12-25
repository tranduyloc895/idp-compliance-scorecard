# Recommender dùng cấu hình thật của workload (PR 3, Buổi 8)

**Ngày:** 2026-12-25
**Thành phần:** compliance-engine, gitops, docs
**Loại:** fix, experiment

## Mô tả

Sửa vấn đề 5.4 từ audit ("chưa đọc manifest workload thực tế"). Phép đo ở PR #34 cho thấy rule và AI phải đoán cổng, selector và image tag vì chỉ biết tên container và image.

- Engine đọc spec của Deployment, StatefulSet, DaemonSet khi scan và gắn phần cần thiết vào check FAIL. **Không lấy env, command, args** vì ngữ cảnh này được gửi tới Gemini. Lỗi đọc chỉ ghi log, không ảnh hưởng `valid`, coverage hay điểm.
- Lấy digest image đang chạy từ VulnerabilityReport.
- Rule `SC-001` ghim digest thật; không có digest thì chỉ hướng dẫn, không bịa tag. `WS-003` mount `/tmp`, `/var/run` và đường dẫn riêng của nginx, bỏ chỗ đã mount. `PC-003` dùng cổng thật; workload đã có probe exec/tcpSocket thì đề xuất ngoại lệ thay vì đổi sang httpGet.
- Prompt `context_enriched` phiên bản 2: cấm `spec.selector`, cấm bịa tag, yêu cầu container vẫn chạy được, cho phép trả lời "không có bản vá phù hợp".
- Thực nghiệm v2 chốt cách đo trước: `docs/experiments/patch-v2.md`, có tập held-out 25 mẫu.

## Các file đã thay đổi

- `compliance-engine/app/collector/workloads.py` (mới), `aggregator.py`, `trivy.py`, `app/normalizer/mapper.py`, `app/api/routes/scan.py`
- `compliance-engine/app/recommender/{rules,prompts,ai_recommender}.py`, `templates/*`
- `idp-gitops/compliance/compliance-engine/clusterrole.yaml` — thêm quyền **đọc** `apps/{deployments,statefulsets,daemonsets}`
- `compliance-engine/scripts/patch_v2_experiment.py` (mới), `check_patch_applicability.py`, workflow `exp-patch-applicability`
- `compliance-engine/tests/test_recommender/test_workload_context.py` (mới), `test_rules.py`, `test_ai_rubric_script.py`

## Ghi chú / Vấn đề còn lại

- Không đổi công thức chấm điểm, policy hay manifest A/B/C.
- Quyền đọc mới và ngữ cảnh thật chưa kiểm trên EKS (Lab 8).
- `WS-001` và `WS-004` không đổi: vẫn không chạy được với `nginx:latest`.
