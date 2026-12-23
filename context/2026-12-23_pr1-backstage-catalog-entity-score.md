# Buổi 7 — PR 1: Sửa Catalog về monorepo, thêm User và chấm điểm đúng workload trên EntityComplianceCard

**Ngày:** 2026-12-23
**Thành phần:** backstage
**Loại:** feature

## Mô tả
Thực hiện PR 1 (`feat/backstage-catalog-entity-score`) theo `docs/plans/idp-core-completion.md` (một phần audit #25 và đề cương 4.1.3):
- Chuẩn hóa toàn bộ catalog entity (`system.yaml`, `ui.yaml`, `cart.yaml`, `catalog-svc.yaml`, `checkout.yaml`, `orders.yaml`) trỏ đúng monorepo `tranduyloc895/idp-compliance-scorecard`, đường dẫn `idp-microservices/src/<service>` và link CI workflow `ci-<service>.yml` (xóa hoàn toàn link tới hai repo không tồn tại `idp-microservices` và `idp-gitops`).
- Bổ sung User entity `tranduyloc895` thuộc `platform-team` trong `backstage/catalog/org.yaml` để chuẩn bị cho GitHub OAuth sign-in resolver (`usernameMatchingUserEntityName`, PR 2).
- Gắn annotation `idp.compliance/workload: <namespace>/<deployment>` cho cả 5 service (`catalog-svc` ánh xạ tới `retail-store/catalog`).
- Cập nhật `EntityComplianceCard` (tách hook `useEntityWorkloadScore`): đọc annotation của entity qua `useEntity()`, gọi `GET /scores/workloads?namespace=<ns>` và chỉ hiển thị điểm của đúng workload tương ứng (kèm nhãn `<ns>/<workload>` và domain breakdown WS/SC/PC). Khi thiếu annotation, namespace trả 404, hoặc workload chưa có trong kết quả thì hiển thị trạng thái "No compliance data", **không** fallback sang điểm cluster `/scores`. Giữ nguyên cách hiển thị scan không hợp lệ (`—`, chip `Invalid scan · coverage N%`, danh sách nguồn thiếu).
- Bổ sung 7 unit test Jest cho `parseWorkloadAnnotation` và `EntityComplianceCard`, đồng thời cập nhật `app.test.ts` (Playwright E2E) và `scripts/backstage-e2e.sh` để kiểm tra: card khớp điểm engine của workload tương ứng (gồm ánh xạ `catalog-svc` → `retail-store/catalog`), không gọi `/scores` trên EntityPage, xử lý no-data và scan không hợp lệ, User `tranduyloc895` và không còn link tới repo cũ.

## Các file đã thay đổi
- `backstage/catalog/org.yaml` — thêm User `tranduyloc895` thuộc `platform-team`.
- `backstage/catalog/system.yaml` — sửa link về `tranduyloc895/idp-compliance-scorecard/tree/main/{idp-microservices,idp-gitops}`.
- `backstage/catalog/ui.yaml`, `cart.yaml`, `catalog-svc.yaml`, `checkout.yaml`, `orders.yaml` — cập nhật `github.com/project-slug`, link source/CI về monorepo và thêm annotation `idp.compliance/workload`.
- `backstage/plugins/compliance-scorecard/src/hooks/useEntityWorkloadScore.ts` (mới) — parse annotation và fetch điểm workload từ `/scores/workloads?namespace=<ns>`.
- `backstage/plugins/compliance-scorecard/src/components/EntityComplianceCard/EntityComplianceCard.tsx` — hiển thị điểm đúng workload, trạng thái no-data không fallback cluster, giữ hiển thị invalid scan.
- `backstage/plugins/compliance-scorecard/src/components/EntityComplianceCard/EntityComplianceCard.test.tsx` (mới) — 7 unit test Jest.
- `backstage/plugins/compliance-scorecard/src/index.ts` — export `COMPLIANCE_WORKLOAD_ANNOTATION` và `parseWorkloadAnnotation`.
- `backstage/packages/app/e2e-tests/app.test.ts` — sửa step 5 entity (chờ `/scores/workloads?namespace=retail-store`, kiểm không gọi `/scores`, kiểm link monorepo) và thêm test kiểm khớp điểm engine cho `ui`, `catalog-svc`, no-data `orders` và invalid scan.
- `scripts/backstage-e2e.sh` — chờ User trong catalog và kiểm tự động annotation `idp.compliance/workload`, `project-slug`, User `tranduyloc895` và không còn link repo cũ.

## Ghi chú / Vấn đề còn lại
- Kiểm chứng local đã PASS: `validate-local.sh` (placeholders, yaml, sh, pytest 199 passed), WSL `yarn tsc`, `yarn workspace @internal/plugin-compliance-scorecard lint`, `yarn workspace app lint`, Jest unit tests 7/7 PASS, `yarn build:backend`, `yarn contract:build` + `node scripts/contract-check.mjs` OK.
- CI `validate` (gồm Docker build + `backstage-e2e` Playwright) chạy trên PR; kiểm chứng trực tiếp bằng trình duyệt thật trên EC2 với dữ liệu EKS `retail-store` sẽ thực hiện ở Lab 7 (Bước 6).

