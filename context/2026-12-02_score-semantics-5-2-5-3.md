# Điểm đáng tin (audit 5.2) và điểm theo workload A/B/C (audit 5.3)

**Ngày:** 2026-12-02
**Thành phần:** compliance-engine, backstage, other (scripts)
**Loại:** fix

## Mô tả
Giai đoạn A của buổi lab 2 (`docs/plans/aws-session-2-prompt.md`), branch `fix/score-semantics`. Sửa vấn đề 5.2 và 5.3 từ audit.

### 5.2 — thiếu dữ liệu không còn là 100 điểm
- **Collector không nuốt lỗi.** Trước đây `_get_*` bắt mọi exception rồi trả `[]`. Giờ `_collect()` raise; `BaseCollector.collect_result()` trả `SourceResult` với status `ok` (≥ 1 report), `empty` (gọi thành công nhưng 0 report, hoặc ConfigMap kube-bench còn `{}`) hoặc `error` (API lỗi, thiếu quyền, CRD chưa cài → 404, JSON hỏng). Kèm theo là `reports`, `covered` (resource có report) và `error`.
- **Aggregator** trả `CollectionResult(findings, sources)`. Một nguồn lỗi không dừng các nguồn khác nhưng được ghi lại.
- **Scorer:** mỗi domain có `status` là `ok`, `missing`, `error` hoặc `not_applicable`; `score = null` khi không `ok`.
  - Nguồn bắt buộc theo phạm vi nằm ở `REQUIRED_SOURCES` (`app/scorer/weights.py`): cluster cần kube-bench cho CS, Kyverno cho WS/PC, Kyverno + Trivy cho SC; workload/namespace không có CS; infrastructure chỉ có CS (kube-bench).
  - Kyverno và kube-bench báo cả pass lẫn fail, nên 0 kết quả cho một domain được tính là `missing`.
  - Trivy chỉ báo lỗ hổng: có report mà 0 CVE thì domain đó **sạch thật** (100); không có report thì `missing`.
  - `overall_score` = Σ w·s / Σ w trên các domain `ok` (`null` nếu không có domain nào `ok`).
  - `coverage` = Σ w(ok) / Σ w(domain áp dụng); `valid` = coverage bằng 1.
- **Scan:** `ScanRecord.valid` và `source_status` (`{source: {status, reports, findings, error}}`).
  - Scan cluster hợp lệ khi đủ 3 nguồn `ok`; scan namespace chỉ cần Kyverno + Trivy, vì kube-bench chỉ ảnh hưởng điểm hạ tầng.
  - Scan thiếu nguồn vẫn `completed` nhưng `valid=false`, kèm `error_message` liệt kê nguồn thiếu.

### 5.3 — đơn vị chấm điểm
- `ScoreScope`:
  - `cluster`: mọi finding.
  - `namespace`: finding namespaced, không gồm kube-bench.
  - `workload`: một Deployment/StatefulSet/CronJob…
  - `infrastructure`: kube-bench + ClusterPolicyReport.
- Mỗi scan lưu nhiều `ScoreRecord`: scope chính (cluster hoặc namespace), infrastructure, và một bản ghi cho mỗi workload.
- **Quy resource về workload** (`app/scorer/workloads.py`) theo quy ước tên của Kubernetes, vì report không có ownerReferences:
  - ReplicaSet `<deploy>-<pod-template-hash>` → Deployment.
  - Pod `<deploy>-<hash>-<5>` → Deployment; Pod `<sts>-N` → StatefulSet.
  - Job/Pod `<cron>-<số>` → CronJob.
  - Bảng ký tự an toàn (không nguyên âm) giúp tránh nhận nhầm tên thường. Pod của DaemonSet và Pod trần giữ nguyên.
- **finding_id theo workload.** Kyverno: policy + workload + rule đã bỏ tiền tố `autogen-`. Trivy: CVE + workload + container + package. `merge_duplicates()` gộp cùng một check trên Deployment/ReplicaSet/Pod và giữ kết quả xấu nhất. ID giữ nguyên qua các lần rollout, đủ để so finding trước/sau ở vòng E2E (DoD 5).
- `FindingRecord` có thêm `workload_kind`/`workload_name`; `GET /findings?workload=`.
- **API:**
  - `GET /scores` chỉ trả scope `cluster` (bản ghi cũ có scope NULL và namespace NULL vẫn được nhận).
  - Thêm `GET /scores/workloads?namespace=&scan_id=` và `GET /scores/infrastructure`.
  - `GET /scores/{namespace}` chỉ trả scope `namespace`.
  - `/scores/history` có thêm `workload=` (cần `namespace`), trả thêm `coverage`/`valid`.
- AI summary đọc score `cluster`/`namespace`, không đọc score workload/hạ tầng. Prompt chịu được giá trị `null`.

### Contract và plugin
- `ComplianceApi.ts` thêm các trường mới:
  - `DomainScore`: `status`, `score: number | null`, `warned`.
  - `ScoresResponse`: `overall_score`/`classification` nullable, `scope`, `workload_*`, `coverage`, `valid`, `sources`, `source_counts`.
  - `Finding.workload`, `WorkloadScoresResponse`, cùng hai method `getWorkloadScores` và `getInfrastructureScores`.
- Adapter có thêm `toWorkloadScores` và map trường `workload`.
- Component chỉ sửa tối thiểu: điểm `null` hiển thị "—"; domain `not_applicable` bị ẩn; domain `missing`/`error` hiện thanh xám; chip hiển thị coverage khi `valid=false`.
- `contract-check.mjs` kiểm `status ok ⇔ score là number`, `scope`, `coverage`, `valid`, `workloads.json` (3 workload) và `infrastructure.json`.

### Scripts
- `engine-smoke.sh`: sau scan cluster, kiểm `valid` và 3 nguồn `ok`, cùng việc finding được gán workload. Sau đó chạy scan namespace `compliance-test` và kiểm:
  - `GET /scores` **vẫn** trả scan cluster.
  - Có 3 điểm workload `valid` và A < C < B.
  - Infrastructure chỉ có kube-bench; namespace không có kube-bench.
  - Số finding theo workload khớp `total_findings`.
  - In bảng `scores-abc.md`.
- `smoke.sh` (EKS): scan `valid`, 3 điểm workload `valid` không có kube-bench, workload nào cũng có kết quả Kyverno, điểm hạ tầng chỉ từ kube-bench, thứ hạng A < C < B. Script lấy finding theo workload × nguồn, ghi `scores-abc.md`, và lấy rule recommendation cho finding Kyverno FAIL của **workload A**.

## Kết quả trên fixture `scenario-abc` (dữ liệu MÔ PHỎNG, không phải đo trên cluster)
| workload | score | class | WS | SC | PC |
|---|---|---|---|---|---|
| workload-a-poor | 0.0 | poor | 0 | 0 | 0 |
| workload-c-fair | 34.49 | poor | 45 | 0 | 66.67 |
| workload-b-excellent | 100.0 | excellent | 100 | 100 | 100 |

Infrastructure 55.0 (kube-bench 5 check); cluster 35.31. C bị xếp Poor chứ không phải Fair như kỳ vọng: Trivy chỉ đóng góp finding FAIL, nên 3 CVE (1 CRITICAL, 2 HIGH) cộng với penalty kéo SC về 0. Đây là công thức chấm điểm có sẵn, buổi này không đổi.

## Kiểm chứng
- pytest 104 passed (thêm `test_coverage.py`, `test_scopes.py`, `test_source_status.py`, `test_scores_routes.py`).
  - Test cũ đang khẳng định hành vi sai đã được đổi: `[] → 100`, collector trả `[]` khi lỗi API.
  - Có test cho `[]`, collector lỗi, CRD thiếu (404), ConfigMap kube-bench `{}`/404/JSON hỏng, Trivy report 0 CVE, Kyverno gộp Deployment/ReplicaSet/Pod, và ID ổn định qua rollout.
- `tsc` typecheck + contract build OK. `contract-check.mjs` chạy trên response dựng từ pipeline fixture (không DB): OK.
- Đoạn scan/score của `smoke.sh` chạy với `api` giả (response fixture): 8/8 PASS.
- `validate-local.sh`: 6/6 PASS.
- **Chưa kiểm:** route API với PostgreSQL thật (kiểm ở `engine-smoke` trong CI); `smoke.sh` trên EKS (giai đoạn B).

## Các file đã thay đổi
- `compliance-engine/app/collector/{base,aggregator,kyverno,trivy,kubebench}.py`
- `compliance-engine/app/models/{score,scan,finding}.py`
- `compliance-engine/app/normalizer/mapper.py`
- `compliance-engine/app/scorer/{engine,weights}.py`, `scopes.py` (mới), `workloads.py` (mới)
- `compliance-engine/app/api/routes/{scan,scores,findings,ai_analysis}.py`, `app/recommender/{ai_recommender,prompts}.py`
- `compliance-engine/fixtures/generate_scenario_abc.py`, `fixtures/scenario-abc/vulnerabilityreports.json` (tên ReplicaSet có pod-template-hash)
- `compliance-engine/tests/...` (4 file mới; `test_engine.py`, `test_fixture_mode.py`, `test_kyverno.py` sửa)
- `backstage/plugins/compliance-scorecard/src/api/{ComplianceApi,ComplianceClient,adapters}.ts`, 4 component (DomainBreakdown, EntityComplianceCard, ScoreOverview, ScoreTrend)
- `scripts/engine-smoke.sh`, `scripts/contract-check.mjs`, `scripts/smoke.sh`

## Ghi chú / Vấn đề còn lại
- **Schema DB đổi** (cột mới ở `scores`, `scans`, `findings`). `create_all` không ALTER bảng có sẵn, nên DB cũ (volume compose local) phải xoá (`docker compose down -v`). EKS dựng mới mỗi buổi nên không bị ảnh hưởng.
- Chưa có trạng thái `stale` (report cũ). Audit 5.2 có nhắc nhưng DoD buổi này không yêu cầu.
- Quy workload theo tên là heuristic. Pod của DaemonSet và Pod trần trở thành "workload" riêng có kind Pod.
- Workload chỉ có finding Kyverno + Trivy; kube-bench là check cấp node, thuộc điểm hạ tầng. DoD 4 ("mỗi workload có finding theo 3 nguồn") được hiểu là Kyverno + Trivy theo workload, còn kube-bench nằm ở điểm hạ tầng của cùng scan.
- Ruff báo lỗi style có từ trước (UP045 `Optional`…); ruff không chạy trong CI.
