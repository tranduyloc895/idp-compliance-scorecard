scan_id=2 namespace=compliance-test

| workload | score | class | coverage | valid | kyverno | trivy check | CVE (không chấm) | domains |
|---|---|---|---|---|---|---|---|---|
| workload-a-poor | 31.15 | poor | 1.0 | True | 9 | 3 | 13 | workload=15.0 supply=75.0 platform=0.0 |
| workload-b-excellent | 100.0 | excellent | 0.6923 | False | 9 | 0 | 0 | workload=100.0 supply=missing platform=100.0 |
| workload-c-fair | 40.64 | poor | 1.0 | True | 9 | 3 | 179 | workload=45.0 supply=20.0 platform=66.67 |

infrastructure: score=28.75 class=poor valid=True kube-bench findings=16 source_counts={'kube-bench': 16}
