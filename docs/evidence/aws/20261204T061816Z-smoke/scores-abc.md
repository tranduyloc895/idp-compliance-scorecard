scan_id=5 namespace=compliance-test

| workload | score | class | coverage | valid | kyverno | trivy | domains |
|---|---|---|---|---|---|---|---|
| workload-a-poor | 16.79 | poor | 1.0 | True | 9 | 1 | workload=15.0 supply=28.33 platform=0.0 |
| workload-b-excellent | 69.23 | fair | 1.0 | True | 9 | 276 | workload=100.0 supply=0.0 platform=100.0 |
| workload-c-fair | 34.49 | poor | 1.0 | True | 9 | 179 | workload=45.0 supply=0.0 platform=66.67 |

infrastructure: score=28.75 class=poor valid=True kube-bench findings=16 source_counts={'kube-bench': 16}
