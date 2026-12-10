#!/usr/bin/env bash
# Bảng check theo image (phương án P2) từ kết quả Trivy JSON, dạng Markdown cho
# GITHUB_STEP_SUMMARY. Dùng bởi validate.yml (job experiment-images) và ci-workload-b.yml.
#   scripts/trivy-p2-summary.sh <trivy.json> <workload> <image>
# Trivy phải chạy với severity CRITICAL,HIGH,MEDIUM và ignore-unfixed, giống bộ lọc
# của trivy-operator: mỗi mức có ≥ 1 CVE có bản sửa thì check của mức đó FAIL.
set -euo pipefail

python3 - "$@" <<'PY'
import json, sys
path, workload, image = sys.argv[1:4]
data = json.load(open(path))
vulns = [v for r in data.get("Results") or [] for v in r.get("Vulnerabilities") or []]
print(f"### {workload}\n\n`{image}`\n")
print("| Check (P2) | CVE có bản sửa | Kết quả |\n|---|---|---|")
for level in ("CRITICAL", "HIGH", "MEDIUM"):
    n = len({v["VulnerabilityID"] for v in vulns if v.get("Severity") == level and v.get("FixedVersion")})
    print(f"| no fixable {level} | {n} | {'PASS' if n == 0 else 'FAIL'} |")
print("\n| CVE | Severity | Package | Installed | Fixed |\n|---|---|---|---|---|")
order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2}
fixable = sorted((v for v in vulns if v.get("FixedVersion")), key=lambda v: (order.get(v.get("Severity"), 9), v["VulnerabilityID"]))
for v in fixable[:30]:
    print(f"| {v['VulnerabilityID']} | {v.get('Severity')} | {v.get('PkgName')} | {v.get('InstalledVersion')} | {v.get('FixedVersion')} |")
other = sorted({v.get("Severity") for v in vulns} - {"CRITICAL", "HIGH", "MEDIUM"})
print(f"\nMức khác trong kết quả: {other or 'không có'}\n")
PY
