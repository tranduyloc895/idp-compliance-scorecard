# Rendered `trivy-operator` Helm Chart (`0.38.1`)

Command (job `operator-config`, run `49484753304`):
```bash
helm template trivy-operator aqua/trivy-operator \
  --version 0.38.1 \
  -n trivy-system \
  -f idp-gitops/platform/trivy-operator/values.yaml
```

## `trivy-operator` Deployment image
```
mirror.gcr.io/aquasec/trivy-operator:0.36.1
```

## ConfigMap `trivy-operator-trivy-config` (`.data`)
```yaml
trivy.repository: "mirror.gcr.io/aquasec/trivy"
trivy.tag: "0.76.1"
trivy.imagePullPolicy: "IfNotPresent"
trivy.additionalVulnerabilityReportFields: ""
trivy.severity: "CRITICAL,HIGH,MEDIUM"
trivy.slow: "true"
trivy.skipJavaDBUpdate: "false"
trivy.includeDevDeps: "false"
trivy.imageScanCacheDir: "/tmp/trivy/.cache"
trivy.filesystemScanCacheDir: "/var/trivyoperator/trivy-db"
trivy.dbRepository: "mirror.gcr.io/aquasec/trivy-db"
trivy.javaDbRepository: "mirror.gcr.io/aquasec/trivy-java-db"
trivy.command: "image"
trivy.sbomSources: ""
trivy.dbRepositoryInsecure: "false"
trivy.useBuiltinRegoPolicies: "false"
trivy.useEmbeddedRegoPolicies: "true"
trivy.supportedConfigAuditKinds: "Workload,Service,Role,ClusterRole,NetworkPolicy,Ingress,LimitRange,ResourceQuota,PersistentVolume,PersistentVolumeClaim"
trivy.ignoreUnfixed: "true"
trivy.timeout: "5m0s"
trivy.mode: "Standalone"
trivy.resources.requests.cpu: "100m"
trivy.resources.requests.memory: "100M"
trivy.resources.limits.cpu: "500m"
trivy.resources.limits.memory: "500M"
```
