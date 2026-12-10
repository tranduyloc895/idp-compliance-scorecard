# Dashboard hiển thị rõ scan không hợp lệ; bỏ request `/findings` thừa khi tải trang

**Ngày:** 2026-12-10
**Thành phần:** backstage
**Loại:** fix

## Mô tả
Buổi "điểm số đáng tin", vấn đề 3, branch `feat/sc-image-checks`.

Lab 2026-12-07, scan 4: Kyverno nhận 429, scan có `valid=false`, coverage 0.35. Ảnh chụp: `docs/evidence/backstage/20261207T035224Z-eks/screenshots/00-scan4-kyverno-error-no-data.jpg`. Dashboard khi đó:
- Thẻ cluster hiện "29/100 Poor · coverage 35%". 29 chỉ là điểm Cluster Security (kube-bench), không phải điểm cluster.
- Biểu đồ xu hướng vẽ scan 4 như một điểm bình thường.
- Domain Breakdown vẽ ba miền `error` thành thanh 0, trông như miền đạt 0 điểm.

Sửa:
- **`ScoreOverview`:** khi `valid=false`, vòng điểm xám với "—", không phân loại.
  - Chip đỏ `⚠ Invalid scan · coverage N%` (`data-testid="score-invalid"`).
  - Dòng ghi nguồn thiếu (`Missing data: kyverno (error)`) và nói rõ điểm một phần chỉ tính trên các miền có dữ liệu.
  - Bộ đếm Critical/High/Failed/Passed bị làm mờ.
- **`EntityComplianceCard`:** cùng cách hiển thị: "—" và chip "Invalid scan".
- **`ScoreTrend`:**
  - Trục x dùng `#<scan_id>` thay cho "Scan i".
  - Scan không hợp lệ có `score = null`: đường nối các scan hợp lệ (`connectNulls`) và scan không hợp lệ là vạch dọc đỏ "invalid". Tooltip ghi "Invalid scan · coverage N% — not plotted".
  - Dòng chú thích `data-testid="trend-invalid-scans"`.
  - Cần ít nhất 2 scan hợp lệ mới vẽ. `valid = null` (bản ghi trước audit 5.2) được coi là hợp lệ.
- **`DomainBreakdown`:** miền `missing`/`error` không có thanh (không còn là thanh 0). Có thêm dòng `No data (not scored, no bar): <miền> (<trạng thái>)` (`data-testid="domain-no-data"`).
- **Request `/findings` thừa:** `useFindings(filters | null)` nhận filter từ trang (`useMemo`). Khi điểm đang tải (chưa biết scan đang hiển thị), filter là `null` và hook không gọi API. Trước đây hook gọi `/findings?limit=200` không có `scan_id` ngay khi tải trang, rồi gọi lại khi có `scan_id`.
- **E2E:** test thứ hai trong `packages/app/e2e-tests/app.test.ts` mock `/scores` và `/scores/history` bằng `page.route` theo đúng dữ liệu scan 2–4 của lab. Test kiểm thẻ "Invalid scan · coverage 35%", dòng "Missing data: kyverno (error)", Domain Breakdown ghi WS/SC "no data (error)", xu hướng ghi scan `#4` không được vẽ, và chụp ảnh `07-invalid-scan`.

Cùng branch (phương án P2): bảng findings hiện CVE (`finding_type=vulnerability`) với trạng thái "CVE" kèm tooltip "not scored", không hiện là FAIL.

## Các file đã thay đổi
- `backstage/plugins/compliance-scorecard/src/components/{ScoreOverview,ScoreTrend,DomainBreakdown,EntityComplianceCard,CompliancePage}/*.tsx`
- `backstage/plugins/compliance-scorecard/src/hooks/useFindings.ts`
- `backstage/packages/app/e2e-tests/app.test.ts`

## Kiểm chứng
- `yarn tsc` và `yarn contract:build` trong WSL (`~/work/idp-backstage`, Node 24.23.0): exit 0.
- **Chưa chạy:** Playwright e2e (cần engine và Postgres trong Docker, chỉ chạy trong CI `backstage-e2e`). Chưa mở trên EC2.
  - Theo `CLAUDE.md`, thay đổi dashboard phải được mở bằng browser thật trên EC2. Việc này để ở bước lab, nếu lab có `--with-backstage`.

## Ghi chú / Vấn đề còn lại
- `WorkloadScoresPanel` đã hiện "no data" cho workload không hợp lệ từ buổi trước (audit 5.2), nên không sửa.
- Điểm một phần của scan không hợp lệ vẫn có trong response API (`overall_score`). Đó là thông tin cho người đọc API; dashboard không hiện nó như điểm cluster.
