# platform/monitoring

Prometheus, Grafana, Alertmanager, Loki và Promtail, triển khai bằng Argo CD vào namespace `monitoring`.

## Thành phần

| Thành phần | Application (sync wave) | Lưu trữ |
|---|---|---|
| Namespace `monitoring` | `platform-namespace` (-10) | – |
| StorageClass `gp3` (mặc định) | `platform-storageclass` (-5) | – |
| Prometheus, Grafana, Alertmanager, node-exporter, kube-state-metrics | `platform-kube-prometheus-stack` (0) | 20 Gi giữ 15 ngày; 5 Gi; 2 Gi |
| Loki (SingleBinary) | `platform-loki` (5) | 10 Gi, giữ 7 ngày |
| Promtail (mỗi node) | `platform-promtail` (10) | – |
| Dashboard Grafana và ServiceMonitor của Compliance Engine | `platform-dashboards` (15) | – |

Phiên bản chart nằm ở `targetRevision` của từng Application trong `idp-gitops/argocd/`. Muốn nâng cấp thì sửa ở đó.

## Số liệu

- **Node và Kubernetes:** node-exporter, kubelet, kube-state-metrics.
- **Service:** chart `charts/microservice` sinh sẵn ServiceMonitor (`monitoring.enabled`, mặc định bật), nên service từ Golden Path được theo dõi ngay.
- **Compliance Engine:** `GET /metrics`, qua `dashboards/servicemonitor-compliance-engine.yaml`. Danh sách số liệu ở `compliance-engine/README.md`.
- **Log:** Promtail đọc log của mọi Pod và đẩy vào `loki-gateway`.

## Dashboard

Tám dashboard trong `dashboards/`, nạp qua ConfigMap có nhãn `grafana_dashboard=1`:

| File | Thư mục Grafana | Nguồn |
|---|---|---|
| `node-exporter-full.json` | Kubernetes | grafana.com 1860 |
| `k8s-cluster-monitoring.json` | Kubernetes | grafana.com 315 |
| `logs-app-loki.json` | Kubernetes | grafana.com 13639 |
| `k8s-views-pods.json` | Kubernetes | grafana.com 15760 |
| `microservices-spring-boot.json`, `microservices-go.json`, `microservices-nestjs.json` | Microservices | không có mã grafana.com |
| `compliance-engine.json` | Compliance | soạn cho dự án |

Thêm dashboard: lưu JSON vào `dashboards/`, khai báo trong `dashboards/kustomization.yaml`, rồi merge.

## Mở Grafana

```bash
kubectl -n monitoring port-forward svc/kps-grafana 3000:80
```

Đăng nhập `admin`; mật khẩu ở SSM `/idp/monitoring/grafana-admin-password`. Giữ Service là `ClusterIP`.

## Cảnh báo

Bốn luật trong `values-kube-prometheus-stack.yaml` (`additionalPrometheusRulesMap`): `UIHighCPULoad`, `UIHpaMaxedOut`, `RetailStorePodPending`, `ClusterNodeScaledUp`.

Cấu hình định tuyến là `alertmanager.tmpl.yaml`. `scripts/k8s-secrets.sh` điền chat id từ SSM rồi lưu thành Secret `monitoring/alertmanager-config`; token và chat id không nằm trong Git. Để nhận cảnh báo qua Telegram, đặt `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHAT_ID` trong `scripts/secrets.env`, chạy `scripts/ssm-put-secrets.sh` rồi `scripts/k8s-secrets.sh`. Thiếu một trong hai thì cảnh báo chỉ hiện trên giao diện Alertmanager.

## Dựng và hủy

Dùng `scripts/aws-up.sh` và `scripts/aws-down.sh` ở gốc repo. `aws-down.sh` xóa Application trước để EBS của các PVC được giải phóng cùng cụm.
