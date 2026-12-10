# Image của workload B ("excellent") cho thực nghiệm chấm điểm (phương án P2).
#
# Image nginx chính thức (stable, alpine-slim) ghim digest, cộng `apk upgrade` để
# lấy bản vá Alpine mà upstream chưa build lại (2026-12-10: busybox
# CVE-2026-140044 High, sửa ở r32; zlib Medium). CI `ci-workload-b.yml` build,
# chặn nếu Trivy còn thấy CVE CRITICAL/HIGH có bản sửa, push ECR
# retail-store/workload-b-excellent rồi ghi tag@digest vào ../deployment.yaml.
#
# Cấu hình nginx (cổng 8080, PID và thư mục tạm trong /tmp) nằm ở ../configmap.yaml,
# không nằm trong image. Argo CD (directory, recurse) chỉ đọc file YAML/JSON nên
# file này không bị coi là manifest.
FROM nginx:1.30.9-alpine-slim@sha256:42e4bf30f03dc544d9e7d5e3c09bb8eb7dea1e72f6892c9f828474c8d8e2ec84

RUN apk upgrade --no-cache

# UID 101 = user nginx của image; Deployment cũng đặt runAsUser: 101.
USER 101
EXPOSE 8080
