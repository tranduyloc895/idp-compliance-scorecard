# CPU request cỡ lab cho 2× t3.large và chẩn đoán cluster-autoscaler

**Ngày:** 2026-11-30
**Thành phần:** gitops, other (CI, scripts)
**Loại:** fix

## Mô tả
Sửa lỗi 3 của lần dựng EKS đầu tiên (`context/2026-11-16_aws-lab-1-eks-first-run.md`): pod Pending `Insufficient cpu` (loki, cart ×2, catalog, ui) dù CPU dùng thật chỉ 8–38%, và cluster-autoscaler không thêm node.

### Đo trước khi sửa (CI, `scripts/resource-requests.py` trên manifest render)
Tổng CPU request thường trực ≈ **4,8–5,1 core** so với allocatable **3,86 core** (2 × t3.large ≈ 1930m) → **~130%**. Phần lớn: retail-store 2,5 core (4 service × 2 replica, Java 256m, ui HPA min 2), platform 1,45 core, compliance 0,35, kube-system (ước tính addon EKS) 0,63.

### Thay đổi (limit giữ nguyên, chỉ hạ request)
| Thành phần | Trước | Sau |
|---|---|---|
| chart microservice `replicas` / `hpa.minReplicas` mặc định | 2 / 2 | 1 / 1 |
| ui HPA `minReplicas` (max 6 giữ nguyên) | 2 | 1 |
| ui, cart, orders CPU request | 256m | 100m |
| catalog (mặc định chart), checkout | 128m | 64m |
| catalog-mysql, orders-postgres | 250m | 100m |
| cart-dynamodb, checkout-redis | 100m | 50m |
| prometheus, loki | 200m | 100m |
| Kyverno admission/background/reports/cleanup | 100m (mặc định chart) | 50m |

Kết quả CI (run 46343368011): **2958m / 3860m = 77%** (budget 85%), memory ≈ 6,2 Gi + kube-system.

### CI / script
- `scripts/resource-requests.py` (gọi trong `k8s-render-check.sh`): cộng request theo namespace (Deployment/StatefulSet × replicas, có tính HPA `minReplicas` và `replicas: null` = 1; DaemonSet × số node; CR Prometheus/Alertmanager), cộng ước tính addon EKS, **fail nếu > 85% allocatable**. Số node lấy từ `node_desired_size` của Terraform.
- `validate.yml`: artifact `rendered-manifests` trước đây không bao giờ được tạo (upload-artifact ≥ 4.4 bỏ thư mục ẩn `.render/`) → `include-hidden-files: true`.

### Cluster-autoscaler
Không có log của lần trước nên chưa xác định chắc nguyên nhân. Cấu hình (IRSA `kube-system:cluster-autoscaler`, SA do Terraform tạo, `autoDiscovery.clusterName`, max 3) trông đúng. Nghi vấn chính: chart 9.37 (CA 1.30) chạy image ép lên v1.35.0 → RBAC của chart có thể thiếu quyền CA 1.35 cần; đã sửa bằng chart 9.59.0 (app 1.35.0) ở `context/2026-11-30_chart-upgrades-k8s-1-35.md`. Nghi vấn phụ: policy IRSA cho `SetDesiredCapacity` chỉ khi ASG có tag `kubernetes.io/cluster/<cluster>=owned`.
- Thêm `collect_diagnostics` (lib.sh), gọi khi `aws-up` timeout hoặc `smoke` fail: log + status configmap của CA, tag/min/max/desired của ASG, allocation từng node, pod không Running, event Warning, điều kiện Argo CD app → `docs/evidence/aws/<ts>/diagnostics/`.

## Các file đã thay đổi
- `idp-gitops/charts/microservice/values.yaml`, `idp-gitops/apps/{ui,cart,orders,checkout}/values.yaml`, `idp-gitops/apps/databases/*/deployment.yaml`
- `idp-gitops/platform/kyverno/values.yaml`, `idp-gitops/platform/monitoring/values-{kube-prometheus-stack,loki}.yaml`
- `scripts/resource-requests.py` (mới), `scripts/k8s-render-check.sh`, `scripts/lib.sh`, `scripts/aws-up.sh`, `scripts/smoke.sh`, `.github/workflows/validate.yml`

## Ghi chú / Vấn đề còn lại
- Kiểm chứng: validate-local PASS (lần đầu terraform lỗi mạng khi tải provider, chạy lại pass); CI validate pass. **Chưa kiểm trên cluster.**
- Request thấp hơn làm HPA của ui (60% của 100m) scale sớm hơn khi có tải — phù hợp để demo HPA + CA, nhưng có thể dao động.
- Trivy scan job do operator tạo (không có trong render, tối đa 3 song song) dùng phần dư ~0,9 core.
- Ước tính addon EKS (155m/node + 320m) là hằng số trong script, chưa đối chiếu với cluster; `nodes-allocated.txt` của diagnostics sẽ cho số thật.
