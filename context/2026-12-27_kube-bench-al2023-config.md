# kube-bench đọc sai file cấu hình kubelet trên AL2023

**Ngày:** 2026-12-27
**Thành phần:** gitops, docs
**Loại:** fix, experiment

## Mô tả

Ba check hạ tầng FAIL ở mọi lab trước (`CIS-3.2.1`, `CIS-3.2.2`, `CIS-3.2.6`) là **báo sai**. Kubelet của AL2023 chạy với `--config=/etc/kubernetes/kubelet/config.json`; kube-bench v0.8.0 chỉ biết `kubelet-config.json`, nên rơi xuống đọc `/var/lib/kubelet/kubeconfig` và không thấy các trường cần kiểm.

- `configz` trên cả 3 node: `anonymous.enabled=false`, `authorization.mode=Webhook`, `protectKernelDefaults=true`.
- Chạy một lần với đường dẫn đúng: 13 PASS, 0 FAIL, 3 WARN (trước: 7 PASS, 3 FAIL, 6 WARN). Đổi kết quả: 3.2.1, 3.2.2, 3.2.3, 3.2.4, 3.2.6, 3.2.11.
- CronJob sửa đường dẫn trong bản sao cấu hình của kube-bench trước khi chạy.

**Ảnh hưởng:** điểm hạ tầng (28.75, dự kiến 81.25) và điểm toàn cụm của mọi lab trước. Không ảnh hưởng A/B/C, điểm service, và các thực nghiệm bản vá trên `kind`.

## Các file đã thay đổi

- `idp-gitops/platform/kube-bench/cronjob.yaml`
- `docs/evidence/aws/20261227T081500Z-lab9/kube-bench/**`

## Ghi chú / Vấn đề còn lại

- Đo sau khi merge PR #38 trên cùng cụm: hạ tầng 28.75 → **81.25**, toàn cụm 20.95 → **39.71**. Dự kiến 81.25 khớp số đo.
- Không đổi công thức chấm điểm. WARN vẫn nằm trong mẫu số.
- Ba mẫu kube-bench `S16`–`S18` của rubric 2026-12-22 dựa trên các FAIL sai này. Khuyến nghị cho chúng vẫn đúng về nội dung CIS, nhưng vi phạm không có thật trên cụm.
