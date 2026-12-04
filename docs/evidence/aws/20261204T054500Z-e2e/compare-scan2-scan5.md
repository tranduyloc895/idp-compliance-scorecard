# So sánh trước/sau — vòng E2E lab 3

- Scan trước: `2` valid=True started=2026-12-04T05:39:02.598650
- Scan sau: `5` valid=True started=2026-12-04T06:19:03.967411

| workload | điểm trước | điểm sau | Δ | WS trước→sau | SC trước→sau | PC trước→sau | Kyverno | Trivy | valid trước/sau |
|---|---|---|---|---|---|---|---|---|---|
| workload-a-poor | 8.72 | 16.79 | 8.07 | 0.0→15.0 | 28.33→28.33 | 0.0→0.0 | 9→9 | 1→1 | True/True |
| workload-c-fair | 34.49 | 34.49 | 0.0 | 45.0→45.0 | 0.0→0.0 | 66.67→66.67 | 9→9 | 179→179 | True/True |
| workload-b-excellent | 69.23 | 69.23 | 0.0 | 100.0→100.0 | 0.0→0.0 | 100.0→100.0 | 9→9 | 276→276 | True/True |

## Finding của workload-a-poor theo finding_id

| finding_id | nguồn | trước | sau |
|---|---|---|---|
| `KYV-disallow-latest-tag-59d5e4c1` | kyverno | fail | fail |
| `KYV-disallow-latest-tag-f2f240a0` | kyverno | pass | pass |
| `KYV-disallow-privilege-escalation-b6bb7733` **←** | kyverno | fail | pass |
| `KYV-drop-all-capabilities-e1f78bd5` | kyverno | fail | fail |
| `KYV-require-labels-a1bf7e3d` | kyverno | fail | fail |
| `KYV-require-probes-70cc79e8` | kyverno | fail | fail |
| `KYV-require-read-only-rootfs-075b8078` | kyverno | fail | fail |
| `KYV-require-resource-limits-ada25529` | kyverno | fail | fail |
| `KYV-require-run-as-non-root-0950b346` | kyverno | fail | fail |
| `TRV-CVE-2026-124851-b1e7fb91` | trivy | fail | fail |

- finding đổi trạng thái: ['KYV-disallow-privilege-escalation-b6bb7733']
- `KYV-disallow-privilege-escalation-b6bb7733`: trước=fail, sau=pass
- workload-b-excellent: tập finding (id, trạng thái) giống hệt trước/sau: True
- workload-c-fair: tập finding (id, trạng thái) giống hệt trước/sau: True
