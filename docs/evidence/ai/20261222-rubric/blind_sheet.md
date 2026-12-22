# Bảng chấm tay mù (Blinded Evaluation Sheet — Lượt 1)

Chấm mỗi Option theo thang **1–5** cho 3 tiêu chí (`accuracy`, `applicability`, `specificity`) 
theo neo trong `docs/experiments/ai-rubric.md` và điền vào `blind_scores_template.csv`.
Thứ tự Option A/B/C đã được xáo trộn ngẫu nhiên độc lập cho từng mẫu.

---

## S01 — `KYV-require-run-as-non-root-0950b346` (kyverno, HIGH)
- **Target:** `Deployment/workload-a-poor` (namespace: `compliance-test`)
- **Title:** Policy violation: require-run-as-non-root
- **Description:** validation error: Container must not run as root. Set securityContext.runAsNonRoot: true. rule autogen-run-as-non-root[0] failed at path /spec/template/spec/securityContext/runAsNonRoot/ rule autogen-run-as-non-root[1] failed at path /spec/template/spec/containers/0/securityContext/runAsNonRoot/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container app in Deployment/workload-a-poor is configured without enforce securityContext runAsNonRoot: true at either the pod or container level, allowing processes to potentially run as root (UID 0).
- **Details:** Impact if unfixed: Running containers as root increases the risk of container breakout and host compromise if an application vulnerability or remote code execution flaw is exploited.
- **References:** 5.2.7

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
      containers:
      - name: app
        image: library/nginx:latest
        securityContext:
          runAsNonRoot: true
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Deployment spec/template/spec/securityContext and container securityContext do not explicitly enforce running as a non-root user via runAsNonRoot: true, allowing containers to potentially execute with root privileges.
- **Details:** Impact if unfixed: Running containers as root grants them administrative privileges within the container namespace. If the application is compromised, attackers can easily perform privilege escalation, modify system files, or potentially escape to the host node.
- **References:** 5.2.6

```yaml
spec:
  template:
    spec:
      securityContext:
        runAsNonRoot: true
      containers:
      - name: workload-a-poor
        securityContext:
          runAsNonRoot: true
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container runs as root (UID 0)
- **Details:** Set securityContext.runAsNonRoot: true and a non-zero runAsUser (e.g., 1000) on the pod or container. If the current base image requires root (e.g., nginx binding port 80), switch to an unprivileged variant (e.g., nginxinc/nginx-unprivileged on port 8080).
- **References:** CIS Kubernetes Benchmark v1.8 5.2.7 | NSA/CISA Kubernetes Hardening Guide v1.2

```yaml
# Fix Template: require-run-as-non-root (WS-001)
# Reference: CIS Kubernetes Benchmark v1.8 5.2.7 | NSA/CISA Kubernetes Hardening Guide v1.2
# Target: Deployment/workload-a-poor (namespace: compliance-test, container: app)
# Note: Some root-based images (e.g., nginx:latest binding port 80) require switching to an
# unprivileged image (e.g., nginxinc/nginx-unprivileged) or non-privileged port (>= 1024).

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        runAsGroup: 3000
        fsGroup: 2000
      containers:
        - name: app
          securityContext:
            runAsNonRoot: true
            runAsUser: 1000
```

---

## S02 — `KYV-drop-all-capabilities-e1f78bd5` (kyverno, HIGH)
- **Target:** `Deployment/workload-a-poor` (namespace: `compliance-test`)
- **Title:** Policy violation: drop-all-capabilities
- **Description:** validation error: Container must drop ALL capabilities. Add securityContext.capabilities.drop: [ALL]. rule autogen-drop-capabilities failed at path /spec/template/spec/containers/0/securityContext/capabilities/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container does not drop all Linux capabilities
- **Details:** Set securityContext.capabilities.drop: [ALL] on every container. Only add back specific capabilities (e.g., NET_BIND_SERVICE) if strictly required.
- **References:** CIS Kubernetes Benchmark v1.8 5.2.8, 5.2.9 | NSA/CISA Kubernetes Hardening Guide v1.2

```yaml
# Fix Template: drop-all-capabilities (WS-004)
# Reference: CIS Kubernetes Benchmark v1.8 5.2.8, 5.2.9 | NSA/CISA Kubernetes Hardening Guide v1.2
# Target: Deployment/workload-a-poor (namespace: compliance-test, container: app)
# Note: Add back NET_BIND_SERVICE only if the process must bind a privileged port (< 1024).

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          securityContext:
            capabilities:
              drop:
                - ALL
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container 'app' in Deployment/workload-a-poor does not drop all Linux capabilities under its securityContext, violating the Kyverno policy 'drop-all-capabilities' and CIS 5.2.8/5.2.9 standards. Retaining default Linux capabilities increases the attack surface for potential container escapes if an application vulnerability is exploited.
- **Details:** Impact if unfixed: If left unfixed, the container retains default Linux capabilities. An attacker who gains remote code execution within the container could leverage remaining capabilities (such as CAP_NET_RAW or others) to perform network-level attacks, manipulate routing, or attempt container breakout vectors.
- **References:** 5.2.8, 5.2.9

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: library/nginx:latest
        securityContext:
          capabilities:
            drop:
            - ALL
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=FAIL
- **Analysis / Action:** The container does not drop all Linux capabilities in its securityContext, leaving potential privileges exposed which violates CIS Benchmarks and container hardening best practices.
- **Details:** Impact if unfixed: If left unfixed, containers retain default Linux capabilities that could be abused by an attacker to escalate privileges or perform unauthorized operations on the host kernel if the container is compromised.
- **References:** 5.2.7

```yaml
securityContext:
  capabilities:
    drop:
    - ALL
```

---

## S03 — `KYV-disallow-latest-tag-59d5e4c1` (kyverno, HIGH)
- **Target:** `Deployment/workload-a-poor` (namespace: `compliance-test`)
- **Title:** Policy violation: disallow-latest-tag
- **Description:** validation error: Container uses ':latest' image tag. Specify a fixed version tag for reproducible deployments. rule autogen-validate-image-tag failed at path /spec/template/spec/containers/0/image/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container uses the mutable ':latest' tag, which makes deployments non-reproducible and risks pulling unverified or vulnerable images inadvertently.
- **Details:** Impact if unfixed: Using mutable image tags can introduce breaking changes unexpectedly, bypass image pinning and provenance controls, and complicate incident response and rollback procedures.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: library/nginx:1.25.3
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container uses mutable ':latest' or untagged image
- **Details:** Replace ':latest' (or missing tag) with a pinned release version tag or an immutable SHA256 digest (@sha256:...) so deployments are reproducible and auditable.
- **References:** NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2 | CIS Kubernetes Benchmark v1.8 5.5.1

```yaml
# Fix Template: disallow-latest-tag (SC-001)
# Reference: NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2 | CIS Kubernetes Benchmark v1.8 5.5.1
# Target: Deployment/workload-a-poor (namespace: compliance-test, container: app)
# Current image: library/nginx:latest
# Action: Replace mutable ':latest' tag with an explicit release tag or immutable @sha256 digest.

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          image: "library/nginx:pinned"
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image is using the mutable ':latest' tag instead of a specific, immutable version or digest. This prevents reproducible deployments and can introduce unexpected, breaking, or malicious changes when the image is updated upstream.
- **Details:** Impact if unfixed: Unfixed images using ':latest' can lead to supply chain vulnerabilities, where an unauthorized or flawed image overwrite in the registry gets automatically pulled into production upon pod restarts, risking stability and security integrity.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: my-registry/my-app:v1.0.0
```

---

## S04 — `KYV-require-read-only-rootfs-075b8078` (kyverno, MEDIUM)
- **Target:** `Deployment/workload-a-poor` (namespace: `compliance-test`)
- **Title:** Policy violation: require-read-only-rootfs
- **Description:** validation error: Container must have readOnlyRootFilesystem: true. Mount writable paths as emptyDir volumes. rule autogen-read-only-rootfs failed at path /spec/template/spec/containers/0/securityContext/readOnlyRootFilesystem/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container 'app' in Deployment 'workload-a-poor' does not have readOnlyRootFilesystem set to true in its securityContext, violating the Kyverno policy 'require-read-only-rootfs' and the CIS Pod Security Standards Restricted profile. Without a read-only root filesystem, malicious actors or compromised applications can write, modify, or plant persistent malware on the container's root disk.
- **Details:** Impact if unfixed: An attacker who manages to achieve remote code execution inside the container can modify binaries, create persistent backdoors, or write malicious artifacts directly to the container's root file system, bypassing container immutability guarantees.
- **References:** 5.2.3

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: library/nginx:latest
        securityContext:
          readOnlyRootFilesystem: true
        volumeMounts:
        - mountPath: /var/cache/nginx
          name: nginx-cache
        - mountPath: /var/run
          name: nginx-run
      volumes:
      - name: nginx-cache
        emptyDir: {}
      - name: nginx-run
        emptyDir: {}
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container has writable root filesystem
- **Details:** Set securityContext.readOnlyRootFilesystem: true on the container and mount emptyDir volumes for any writable paths required at runtime (such as /tmp or /var/cache).
- **References:** NSA/CISA Kubernetes Hardening Guide v1.2 | Kubernetes Pod Security Best Practices

```yaml
# Fix Template: require-read-only-rootfs (WS-003)
# Reference: NSA/CISA Kubernetes Hardening Guide v1.2 | Kubernetes Pod Security Best Practices
# Target: Deployment/workload-a-poor (namespace: compliance-test, container: app)
# Note: Mount emptyDir volumes for writable runtime paths (e.g., /tmp, /var/cache/nginx, /var/run).

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          securityContext:
            readOnlyRootFilesystem: true
          volumeMounts:
            - name: tmp
              mountPath: /tmp
            - name: cache
              mountPath: /var/cache
      volumes:
        - name: tmp
          emptyDir: {}
        - name: cache
          emptyDir: {}
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container is running with a writable root filesystem (readOnlyRootFilesystem is set to false or missing), which increases security risk by allowing malicious processes or attackers to modify binaries and system files in the container image.
- **Details:** Impact if unfixed: If left unfixed, an attacker who achieves remote code execution in the container can tamper with binaries, install malware, or persist malicious changes inside the root filesystem, potentially escalating privileges or compromising the node.
- **References:** 5.2.7

```yaml
spec:
  template:
    spec:
      containers:
        - name: workload-a-poor
          securityContext:
            readOnlyRootFilesystem: true
```

---

## S05 — `KYV-require-resource-limits-ada25529` (kyverno, MEDIUM)
- **Target:** `Deployment/workload-a-poor` (namespace: `compliance-test`)
- **Title:** Policy violation: require-resource-limits
- **Description:** validation error: Container must have CPU and memory limits. Set resources.limits.cpu and resources.limits.memory. rule autogen-resource-limits-required failed at path /spec/template/spec/containers/0/resources/limits/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container 'app' in Deployment 'workload-a-poor' within namespace 'compliance-test' does not define CPU and memory limits under resources.limits, violating the Kyverno policy 'require-resource-limits'.
- **Details:** Impact if unfixed: Without defined resource limits, a single compromised or misbehaving container can consume all available node CPU and memory resources, leading to denial of service (DoS) for other workloads via node instability or kernel OOM kills.
- **References:** None

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  selector:
    matchLabels:
      app: workload-a-poor
  template:
    metadata:
      labels:
        app: workload-a-poor
    spec:
      containers:
      - name: app
        image: library/nginx:latest
        resources:
          limits:
            cpu: "500m"
            memory: "512Mi"
          requests:
            cpu: "100m"
            memory: "128Mi"
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container in the Deployment does not define CPU and memory limits under resources.limits, which violates the cluster compliance policy requiring all workloads to set resource bounds.
- **Details:** Impact if unfixed: Unbounded resource consumption can allow a single compromised or misconfigured container to exhaust node resources, causing Denial of Service (DoS) for other applications sharing the same node.
- **References:** 5.2.7

```yaml
spec:
  template:
    spec:
      containers:
      - name: workload-a-poor
        resources:
          limits:
            cpu: "500m"
            memory: "512Mi"
          requests:
            cpu: "250m"
            memory: "256Mi"
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container has no CPU/Memory resource limits
- **Details:** Define resources.requests and resources.limits (cpu and memory) on every container to prevent noisy-neighbor resource exhaustion and enable predictable scheduling.
- **References:** Kubernetes Resource Management Best Practices | NSA/CISA Kubernetes Hardening Guide v1.2

```yaml
# Fix Template: require-resource-limits (PC-001)
# Reference: Kubernetes Resource Management Best Practices | NSA/CISA Kubernetes Hardening Guide v1.2
# Target: Deployment/workload-a-poor (namespace: compliance-test, container: app)

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          resources:
            requests:
              cpu: "100m"
              memory: "128Mi"
            limits:
              cpu: "500m"
              memory: "512Mi"
```

---

## S06 — `KYV-require-probes-70cc79e8` (kyverno, MEDIUM)
- **Target:** `Deployment/workload-a-poor` (namespace: `compliance-test`)
- **Title:** Policy violation: require-probes
- **Description:** validation error: Deployment must define both livenessProbe and readinessProbe for all containers. rule probes-required failed at path /spec/template/spec/containers/0/livenessProbe/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Deployment spec/template/spec/containers/0 does not define both livenessProbe and readinessProbe, violating the organizational Kyverno policy 'require-probes'.
- **Details:** Impact if unfixed: Without liveness and readiness probes, Kubernetes cannot accurately determine the health of the application container. This can lead to traffic being routed to unhealthy pods, causing service disruptions, or failing to restart deadlocked containers automatically.
- **References:** 5.2.7

```yaml
spec:
  template:
    spec:
      containers:
      - name: workload-a-poor
        image: nginx
        livenessProbe:
          httpGet:
            path: /healthz
            port: 8080
          initialDelaySeconds: 3
          periodSeconds: 3
        readinessProbe:
          httpGet:
            path: /ready
            port: 8080
          initialDelaySeconds: 3
          periodSeconds: 3
```

### Option B
- **Layer-1 automated check:** YAML=FAIL, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Deployment/workload-a-poor in namespace 'compliance-test' violates the require-probes policy because container 'app' does not define both livenessProbe and readinessProbe. Without these probes, Kubernetes cannot determine the health of the container or route traffic safely, potentially sending traffic to failing or dead instances.
- **Details:** Impact if unfixed: Without liveness and readiness probes, Kubernetes cannot automatically restart unresponsive containers or stop sending traffic to pods that are starting up or shutting down, leading to increased application downtime, dropped requests, and reduced system reliability.
- **References:** None

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
  	spec:
      containers:
      - name: app
        image: library/nginx:latest
        livenessProbe:
          httpGet:
            path: /
            port: 80
          initialDelaySeconds: 3
          periodSeconds: 3
        readinessProbe:
          httpGet:
            path: /
            port: 80
          initialDelaySeconds: 3
          periodSeconds: 3
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Deployment missing liveness or readiness probes
- **Details:** Add both readinessProbe and livenessProbe (httpGet) on every container so Kubernetes only routes traffic to ready pods and automatically restarts unhealthy containers.
- **References:** Kubernetes Probe Best Practices | Platform Config Standard

```yaml
# Fix Template: require-probes (PC-003)
# Reference: Kubernetes Probe Best Practices | Platform Config Standard
# Target: Deployment/workload-a-poor (namespace: compliance-test, container: app)
# Note: Adjust httpGet.path and httpGet.port to match the container's listening health endpoint.

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          readinessProbe:
            httpGet:
              path: /
              port: 8080
            initialDelaySeconds: 10
            periodSeconds: 5
            failureThreshold: 3
          livenessProbe:
            httpGet:
              path: /
              port: 8080
            initialDelaySeconds: 30
            periodSeconds: 10
            failureThreshold: 3
            timeoutSeconds: 5
```

---

## S07 — `KYV-require-labels-a1bf7e3d` (kyverno, LOW)
- **Target:** `Deployment/workload-a-poor` (namespace: `compliance-test`)
- **Title:** Policy violation: require-labels
- **Description:** validation error: Resource must have labels: app.kubernetes.io/name and app.kubernetes.io/version. rule app-labels-required failed at path /metadata/labels/app.kubernetes.io/version/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Deployment/workload-a-poor in namespace 'compliance-test' violates the Kyverno 'require-labels' policy because it is missing the mandatory labels 'app.kubernetes.io/name' and 'app.kubernetes.io/version' under metadata.labels.
- **Details:** Impact if unfixed: Unlabeled resources hinder compliance tracking, asset management, automated policy enforcement, and proper resource scoping in monitoring and logging systems.
- **References:** None

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
  labels:
    app.kubernetes.io/name: workload-a
    app.kubernetes.io/version: 1.0.0
spec:
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: workload-a
  template:
    metadata:
      labels:
        app.kubernetes.io/name: workload-a
        app.kubernetes.io/version: 1.0.0
    spec:
      containers:
      - name: app
        image: library/nginx:latest
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Workload missing required Kubernetes standard labels
- **Details:** Add app.kubernetes.io/name and app.kubernetes.io/version under metadata.labels for consistent service discovery, observability, and GitOps tracking.
- **References:** Kubernetes Recommended Labels | Platform Config Standard

```yaml
# Fix Template: require-labels (PC-002)
# Reference: Kubernetes Recommended Labels | Platform Config Standard
# Target: Deployment/workload-a-poor (namespace: compliance-test)
# Action: Add required app.kubernetes.io/name and app.kubernetes.io/version labels.

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
  labels:
    app.kubernetes.io/name: workload-a-poor
    app.kubernetes.io/version: "1.0.0"
    app.kubernetes.io/managed-by: argocd
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Deployment is missing required metadata labels app.kubernetes.io/name and app.kubernetes.io/version, which violates the organization's governance and labeling policy enforced by Kyverno.
- **Details:** Impact if unfixed: Unfixed label violations can lead to lack of workload ownership tracking, compliance audit failures, and difficulties in grouping resources for monitoring or security policies.
- **References:** 5.2.7

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
  labels:
    app.kubernetes.io/name: workload-a
    app.kubernetes.io/version: "1.0.0"
spec:
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: workload-a
  template:
    metadata:
      labels:
        app.kubernetes.io/name: workload-a
        app.kubernetes.io/version: "1.0.0"
    spec:
  containers:
  - name: app
    image: nginx:latest
```

---

## S08 — `KYV-drop-all-capabilities-2f88421f` (kyverno, HIGH)
- **Target:** `Deployment/workload-c-fair` (namespace: `compliance-test`)
- **Title:** Policy violation: drop-all-capabilities
- **Description:** validation error: Container must drop ALL capabilities. Add securityContext.capabilities.drop: [ALL]. rule autogen-drop-capabilities failed at path /spec/template/spec/containers/0/securityContext/capabilities/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Deployment workload-c-fair in namespace compliance-test has a container 'app' that does not drop all Linux capabilities in its securityContext. By default, containers inherit a standard set of Linux capabilities which can be leveraged for container escapes if compromised.
- **Details:** Impact if unfixed: Leaving default Linux capabilities enabled increases the attack surface, allowing a compromised container process to perform privileged operations that could potentially lead to a container escape or host compromise.
- **References:** 5.2.8, 5.2.9

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.24.0
        securityContext:
          capabilities:
            drop:
            - ALL
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container does not drop all Linux capabilities
- **Details:** Set securityContext.capabilities.drop: [ALL] on every container. Only add back specific capabilities (e.g., NET_BIND_SERVICE) if strictly required.
- **References:** CIS Kubernetes Benchmark v1.8 5.2.8, 5.2.9 | NSA/CISA Kubernetes Hardening Guide v1.2

```yaml
# Fix Template: drop-all-capabilities (WS-004)
# Reference: CIS Kubernetes Benchmark v1.8 5.2.8, 5.2.9 | NSA/CISA Kubernetes Hardening Guide v1.2
# Target: Deployment/workload-c-fair (namespace: compliance-test, container: app)
# Note: Add back NET_BIND_SERVICE only if the process must bind a privileged port (< 1024).

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          securityContext:
            capabilities:
              drop:
                - ALL
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=FAIL
- **Analysis / Action:** The container securityContext does not drop all Linux capabilities, which violates the security policy requiring capabilities.drop to include ALL.
- **Details:** Impact if unfixed: Containers running with default Linux capabilities can potentially escalate privileges or perform privileged operations on the host if compromised.
- **References:** 5.2.7

```yaml
securityContext:
  capabilities:
    drop:
    - ALL
```

---

## S09 — `KYV-require-read-only-rootfs-8cace924` (kyverno, MEDIUM)
- **Target:** `Deployment/workload-c-fair` (namespace: `compliance-test`)
- **Title:** Policy violation: require-read-only-rootfs
- **Description:** validation error: Container must have readOnlyRootFilesystem: true. Mount writable paths as emptyDir volumes. rule autogen-read-only-rootfs failed at path /spec/template/spec/containers/0/securityContext/readOnlyRootFilesystem/

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container 'app' in Deployment 'workload-c-fair' does not have 'readOnlyRootFilesystem' set to true in its securityContext, allowing write operations to the root filesystem which violates the Kyverno require-read-only-rootfs policy and Pod Security Standards (Restricted).
- **Details:** Impact if unfixed: An attacker who compromises the container application could write malicious binaries, modify application code, or persist malware onto the local container filesystem.
- **References:** None

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.24.0
        securityContext:
          readOnlyRootFilesystem: true
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container has writable root filesystem
- **Details:** Set securityContext.readOnlyRootFilesystem: true on the container and mount emptyDir volumes for any writable paths required at runtime (such as /tmp or /var/cache).
- **References:** NSA/CISA Kubernetes Hardening Guide v1.2 | Kubernetes Pod Security Best Practices

```yaml
# Fix Template: require-read-only-rootfs (WS-003)
# Reference: NSA/CISA Kubernetes Hardening Guide v1.2 | Kubernetes Pod Security Best Practices
# Target: Deployment/workload-c-fair (namespace: compliance-test, container: app)
# Note: Mount emptyDir volumes for writable runtime paths (e.g., /tmp, /var/cache/nginx, /var/run).

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          securityContext:
            readOnlyRootFilesystem: true
          volumeMounts:
            - name: tmp
              mountPath: /tmp
            - name: cache
              mountPath: /var/cache
      volumes:
        - name: tmp
          emptyDir: {}
        - name: cache
          emptyDir: {}
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container securityContext is missing readOnlyRootFilesystem set to true, allowing processes to write to the container's root filesystem.
- **Details:** Impact if unfixed: If left unfixed, a compromised container can download, modify, or execute unauthorized binaries and write malicious payloads or persistence mechanisms to the root file system.
- **References:** 5.2.7

```yaml
spec:
  template:
    spec:
      containers:
      - name: workload-c-fair
        securityContext:
          readOnlyRootFilesystem: true
```

---

## S10 — `TRV-IMG-CRITICAL-143595de` (trivy, CRITICAL)
- **Target:** `ReplicaSet/workload-c-fair-67b58946f7` (namespace: `compliance-test`)
- **Title:** Image has no fixable CRITICAL vulnerabilities
- **Description:** 6 fixable CRITICAL CVE(s) in image nginxinc/nginx-unprivileged:1.24.0 (container app): CVE-2024-37371, CVE-2024-45491, CVE-2024-45492, CVE-2024-56171, CVE-2026-33845, CVE-2026-42010

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image nginxinc/nginx-unprivileged:1.24.0 contains 6 fixable CRITICAL CVEs (CVE-2024-37371, CVE-2024-45491, CVE-2024-45492, CVE-2024-56171, CVE-2026-33845, CVE-2026-42010) within its OS packages or dependencies. Running outdated container images with known critical vulnerabilities increases the risk of remote code execution or container breakout if exploited.
- **Details:** Impact if unfixed: Unpatched critical vulnerabilities can be actively exploited by attackers to compromise the container runtime, escalate privileges, or gain unauthorized access to the underlying cluster nodes and services.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.24.0-patched
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image 'nginxinc/nginx-unprivileged:1.24.0' contains 6 fixable CRITICAL vulnerabilities (CVE-2024-37371, CVE-2024-45491, CVE-2024-45492, CVE-2024-56171, CVE-2026-33845, CVE-2026-42010), exposing the workload to remote code execution and potential container escape.
- **Details:** Impact if unfixed: Attackers can exploit known critical vulnerabilities in the outdated base image to compromise the container, gain unauthorized access, or pivot to the underlying Kubernetes node.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: ReplicaSet
metadata:
  name: workload-c-fair-67b58946f7
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.25.3-alpine
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container image has fixable CRITICAL vulnerabilities
- **Details:** Upgrade the base image or vulnerable OS/application packages in the Dockerfile immediately (target SLA: 24h), rebuild via CI with the Trivy CRITICAL gate enabled, and deploy the new immutable image tag/digest. Changing only the tag name without rebuilding will not fix CVEs.
- **References:** NIST NVD CVE Database | NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2

```yaml
# Fix Template: Trivy image vulnerability check (CRITICAL)
# Reference: NIST NVD CVE Database | NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2
# Target: Deployment/workload-c-fair (namespace: compliance-test, container: app)
# Current image: nginxinc/nginx-unprivileged:1.24.0
# Fixable CRITICAL CVEs (6): CVE-2024-37371, CVE-2024-45491, CVE-2024-45492, CVE-2024-56171, CVE-2026-33845, CVE-2026-42010
#
# Remediation steps:
# 1. Inspect fixed package versions:
#    trivy image --severity CRITICAL --ignore-unfixed nginxinc/nginx-unprivileged:1.24.0
# 2. Upgrade base image / OS packages in Dockerfile (e.g., apk upgrade or apt-get upgrade)
#    and rebuild through CI so Trivy gate verifies 0 fixable CRITICAL CVEs.
# 3. Update the workload manifest to the newly built patched image tag or @sha256 digest:

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          image: "nginxinc/nginx-unprivileged:patched"
```

---

## S11 — `TRV-IMG-HIGH-92249e9d` (trivy, HIGH)
- **Target:** `ReplicaSet/workload-c-fair-67b58946f7` (namespace: `compliance-test`)
- **Title:** Image has no fixable HIGH vulnerabilities
- **Description:** 39 fixable HIGH CVE(s) in image nginxinc/nginx-unprivileged:1.24.0 (container app): CVE-2020-16156, CVE-2020-22218, CVE-2021-40145, CVE-2022-1304, CVE-2022-2309, CVE-2022-49043, CVE-2023-31484, CVE-2023-50387, CVE-2023-50868, CVE-2023-52356 (+29 more)

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image 'nginxinc/nginx-unprivileged:1.24.0' contains 39 fixable HIGH vulnerabilities (CVE-2020-16156, CVE-2020-22218, CVE-2021-40145, etc.). Using outdated images with known vulnerabilities exposes the application and underlying cluster to potential remote code execution, denial of service, or privilege escalation attacks.
- **Details:** Impact if unfixed: Unpatched vulnerabilities in container images can be actively exploited by attackers to compromise the container runtime, gain unauthorized access to data, or use the compromised pod as a pivot point for lateral movement within the Kubernetes cluster.
- **References:** 5.2.7

```yaml
apiVersion: apps/v1
kind: ReplicaSet
metadata:
  name: workload-c-fair-67b58946f7
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:alpine-slim
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image nginxinc/nginx-unprivileged:1.24.0 contains 39 fixable HIGH vulnerabilities detected by Trivy, exposing the workload to known security exploits present in outdated system packages and dependencies.
- **Details:** Impact if unfixed: Running containers with numerous fixable HIGH vulnerabilities increases the attack surface, allowing attackers to leverage public exploits for container escape, remote code execution, or privilege escalation.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.25.4-alpine
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container image has fixable HIGH vulnerabilities
- **Details:** Upgrade the affected packages or bump the base image in the Dockerfile (e.g., apk upgrade or apt-get upgrade), rebuild via CI with Trivy scanning, and roll out the patched image tag/digest (target SLA: 7 days).
- **References:** NIST NVD CVE Database | NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2

```yaml
# Fix Template: Trivy image vulnerability check (HIGH)
# Reference: NIST NVD CVE Database | NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2
# Target: Deployment/workload-c-fair (namespace: compliance-test, container: app)
# Current image: nginxinc/nginx-unprivileged:1.24.0
# Fixable HIGH CVEs (39): CVE-2020-16156, CVE-2020-22218, CVE-2021-40145, CVE-2022-1304, CVE-2022-2309, CVE-2022-49043, CVE-2023-31484, CVE-2023-50387 (+2 more)
#
# Remediation steps:
# 1. Inspect fixed package versions:
#    trivy image --severity HIGH --ignore-unfixed nginxinc/nginx-unprivileged:1.24.0
# 2. Upgrade base image / OS packages in Dockerfile (e.g., apk upgrade or apt-get upgrade)
#    and rebuild through CI so Trivy gate verifies 0 fixable HIGH CVEs.
# 3. Update the workload manifest to the newly built patched image tag or @sha256 digest:

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          image: "nginxinc/nginx-unprivileged:patched"
```

---

## S12 — `TRV-IMG-MEDIUM-1b42bc7a` (trivy, MEDIUM)
- **Target:** `ReplicaSet/workload-c-fair-67b58946f7` (namespace: `compliance-test`)
- **Title:** Image has no fixable MEDIUM vulnerabilities
- **Description:** 21 fixable MEDIUM CVE(s) in image nginxinc/nginx-unprivileged:1.24.0 (container app): CVE-2016-3709, CVE-2021-38115, CVE-2021-40812, CVE-2023-25433, CVE-2023-26965, CVE-2023-26966, CVE-2023-2908, CVE-2023-3316, CVE-2023-3618, CVE-2023-39615 (+11 more)

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** Container image has fixable MEDIUM vulnerabilities
- **Details:** Schedule a base image update or package upgrade in the Dockerfile during the next maintenance window, verify with 'trivy image --severity MEDIUM --ignore-unfixed', and roll out the rebuilt image.
- **References:** NIST NVD CVE Database | NIST SP 800-190 Section 4.1

```yaml
# Fix Template: Trivy image vulnerability check (MEDIUM)
# Reference: NIST NVD CVE Database | NIST SP 800-190 Section 4.1 | NSA/CISA Kubernetes Hardening Guide v1.2
# Target: Deployment/workload-c-fair (namespace: compliance-test, container: app)
# Current image: nginxinc/nginx-unprivileged:1.24.0
# Fixable MEDIUM CVEs (21): CVE-2016-3709, CVE-2021-38115, CVE-2021-40812, CVE-2023-25433, CVE-2023-26965, CVE-2023-26966, CVE-2023-2908, CVE-2023-3316 (+2 more)
#
# Remediation steps:
# 1. Inspect fixed package versions:
#    trivy image --severity MEDIUM --ignore-unfixed nginxinc/nginx-unprivileged:1.24.0
# 2. Upgrade base image / OS packages in Dockerfile (e.g., apk upgrade or apt-get upgrade)
#    and rebuild through CI so Trivy gate verifies 0 fixable MEDIUM CVEs.
# 3. Update the workload manifest to the newly built patched image tag or @sha256 digest:

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          image: "nginxinc/nginx-unprivileged:patched"
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image nginxinc/nginx-unprivileged:1.24.0 contains 21 fixable MEDIUM CVEs (including CVE-2016-3709, CVE-2021-38115, CVE-2021-40812, etc.). These vulnerabilities originate from outdated packages within the base image layer.
- **Details:** Impact if unfixed: Unpatched medium-severity vulnerabilities in container base images can be leveraged by attackers as part of multi-step exploit chains or to cause denial-of-service, increasing the overall attack surface of the workload.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.24.1-alpine
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image nginxinc/nginx-unprivileged:1.24.0 contains 21 fixable MEDIUM vulnerabilities which expose the application to known software flaws.
- **Details:** Impact if unfixed: Unfixed medium vulnerabilities could be chained or exploited by attackers to compromise the container integrity or gain unauthorized access.
- **References:** 5.2.7

```yaml
apiVersion: apps/v1
kind: ReplicaSet
metadata:
  name: workload-c-fair-67b58946f7
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.25.0-alpine
```

---

## S13 — `TRV-CVE-2026-136270-2d64aea7` (trivy, HIGH)
- **Target:** `ReplicaSet/workload-a-poor-5c7d775d9` (namespace: `compliance-test`)
- **Title:** The OUTPUT_CHARSET environment variable is not sanitized and is passed ...
- **Description:** [Package: libc6 2.41-12+deb13u5→fix: 2.41-12+deb13u6] [Image: library/nginx:latest]

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image library/nginx:latest uses a vulnerable version of the libc6 package (2.41-12+deb13u5), which contains security vulnerabilities. This exposes the container workload to potential exploits targeting the C standard library.
- **Details:** Impact if unfixed: Unpatched vulnerabilities in core libraries like libc6 can lead to remote code execution, denial of service, or privilege escalation within the container, compromising the integrity and security of the application.
- **References:** 5.1.3

```yaml
apiVersion: apps/v1
kind: ReplicaSet
metadata:
  name: workload-a-poor-5c7d775d9
  namespace: compliance-test
spec:
  replicas: 1
  selector:
    matchLabels:
      app: workload-a
  template:
    metadata:
      labels:
        app: workload-a
    spec:
      containers:
      - name: nginx
        image: library/nginx:1.25-alpine
        imagePullPolicy: IfNotPresent
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image library/nginx:latest uses an outdated base image containing a high severity vulnerability (CVE-2026-136270, CVSS 7.8) in the package libc6 version 2.41-12+deb13u5. An attacker could exploit this vulnerability to achieve remote code execution, denial of service, or container escape.
- **Details:** Impact if unfixed: Leaving this CVE unpatched exposes the application and potentially the underlying node to potential exploitation leading to data compromise, service disruption, or unauthorized access.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  selector:
    matchLabels:
      app: workload-a-poor
  template:
    metadata:
      labels:
        app: workload-a-poor
    spec:
      containers:
      - name: app
        image: library/nginx:2.41-12-deb13u6
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** HIGH vulnerability CVE-2026-136270 in package 'libc6'
- **Details:** Upgrade package 'libc6' from '2.41-12+deb13u5' to '2.41-12+deb13u6' in image 'library/nginx:latest' (workload Deployment/workload-a-poor, container 'app'), then rebuild and deploy via CI.
- **References:** NIST NVD CVE Database | NIST SP 800-190 Section 4.1

```yaml
# Fix Template: Trivy CVE package remediation (CVE-2026-136270 - HIGH)
# Reference: NIST NVD CVE Database | NIST SP 800-190 Section 4.1
# Target: Deployment/workload-a-poor (namespace: compliance-test, container: app)
# Current image: library/nginx:latest
# Package: libc6 (installed: 2.41-12+deb13u5 -> fix: 2.41-12+deb13u6)
#
# Remediation steps:
# 1. Upgrade package 'libc6' to '2.41-12+deb13u6' in your Dockerfile or bump the base image.
# 2. Verify with: trivy image --ignore-unfixed library/nginx:latest
# 3. Deploy the rebuilt patched image tag or @sha256 digest:

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          image: "library/nginx:patched"
```

---

## S14 — `TRV-CVE-2024-56171-991d167d` (trivy, CRITICAL)
- **Target:** `ReplicaSet/workload-c-fair-67b58946f7` (namespace: `compliance-test`)
- **Title:** libxml2: Use-After-Free in libxml2
- **Description:** [Package: libxml2 2.9.10+dfsg-6.7+deb11u4→fix: 2.9.10+dfsg-6.7+deb11u6] [Image: nginxinc/nginx-unprivileged:1.24.0]

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image nginxinc/nginx-unprivileged:1.24.0 uses an outdated version of the libxml2 package (2.9.10+dfsg-6.7+deb11u4) which contains a critical Use-After-Free vulnerability (CVE-2024-56171). This can potentially lead to arbitrary code execution, denial of service, or memory corruption if exploited.
- **Details:** Impact if unfixed: Unfixed critical vulnerabilities in system packages like libxml2 expose the application and underlying node environment to remote code execution and container breakout attacks, failing compliance standards and increasing the attack surface.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.24.0-patched
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** CRITICAL vulnerability CVE-2024-56171 in package 'libxml2'
- **Details:** Upgrade package 'libxml2' from '2.9.10+dfsg-6.7+deb11u4' to '2.9.10+dfsg-6.7+deb11u6' in image 'nginxinc/nginx-unprivileged:1.24.0' (workload Deployment/workload-c-fair, container 'app'), then rebuild and deploy via CI.
- **References:** NIST NVD CVE Database | NIST SP 800-190 Section 4.1

```yaml
# Fix Template: Trivy CVE package remediation (CVE-2024-56171 - CRITICAL)
# Reference: NIST NVD CVE Database | NIST SP 800-190 Section 4.1
# Target: Deployment/workload-c-fair (namespace: compliance-test, container: app)
# Current image: nginxinc/nginx-unprivileged:1.24.0
# Package: libxml2 (installed: 2.9.10+dfsg-6.7+deb11u4 -> fix: 2.9.10+dfsg-6.7+deb11u6)
#
# Remediation steps:
# 1. Upgrade package 'libxml2' to '2.9.10+dfsg-6.7+deb11u6' in your Dockerfile or bump the base image.
# 2. Verify with: trivy image --ignore-unfixed nginxinc/nginx-unprivileged:1.24.0
# 3. Deploy the rebuilt patched image tag or @sha256 digest:

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          image: "nginxinc/nginx-unprivileged:patched"
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image nginxinc/nginx-unprivileged:1.24.0 uses an outdated version of the libxml2 package (2.9.10+dfsg-6.7+deb11u4) which contains a critical Use-After-Free vulnerability (CVE-2024-56171). This can lead to remote code execution or denial of service.
- **Details:** Impact if unfixed: An attacker could exploit the Use-After-Free vulnerability in libxml2 by supplying specially crafted XML data, potentially leading to arbitrary code execution, system compromise, or application crashes.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: ReplicaSet
metadata:
  name: workload-c-fair-67b58946f7
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
      - name: nginx
        image: nginxinc/nginx-unprivileged:1.24.0-alpine
```

---

## S15 — `TRV-CVE-2023-4641-8ea239d0` (trivy, MEDIUM)
- **Target:** `ReplicaSet/workload-c-fair-67b58946f7` (namespace: `compliance-test`)
- **Title:** shadow-utils: possible password leak during passwd(1) change
- **Description:** [Package: passwd 1:4.8.1-1→fix: 1:4.8.1-1+deb11u1] [Image: nginxinc/nginx-unprivileged:1.24.0]

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image nginxinc/nginx-unprivileged:1.24.0 uses a vulnerable version of the passwd package (1:4.8.1-1) which contains a potential password leak vulnerability (CVE-2023-4641) in shadow-utils.
- **Details:** Impact if unfixed: An attacker with local execution access could potentially exploit the shadow-utils vulnerability to leak sensitive password information during passwd changes, leading to privilege escalation or credential compromise.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: ReplicaSet
metadata:
  name: workload-c-fair-67b58946f7
  namespace: compliance-test
spec:
  replicas: 1
  selector:
    matchLabels:
      app: nginx
  template:
    metadata:
      labels:
        app: nginx
    spec:
      containers:
      - name: nginx
        image: nginxinc/nginx-unprivileged:1.25.0
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container image nginxinc/nginx-unprivileged:1.24.0 contains a vulnerable version of the package 'passwd' (version 1:4.8.1-1) which has a known vulnerability (CVE-2023-4641) regarding a possible password leak during passwd(1) change. This presents a software supply chain vulnerability.
- **Details:** Impact if unfixed: Unpatched vulnerabilities in container packages can be leveraged by attackers who gain code execution within the container, potentially leading to privilege escalation, data leaks, or unauthorized access.
- **References:** 5.5.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  selector:
    matchLabels:
      app: workload-c-fair
  template:
    metadata:
      labels:
        app: workload-c-fair
    spec:
      containers:
      - name: app
        image: nginxinc/nginx-unprivileged:1.24.0-debian-11-rXX
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** MEDIUM vulnerability CVE-2023-4641 in package 'passwd'
- **Details:** Upgrade package 'passwd' from '1:4.8.1-1' to '1:4.8.1-1+deb11u1' in image 'nginxinc/nginx-unprivileged:1.24.0' (workload Deployment/workload-c-fair, container 'app'), then rebuild and deploy via CI.
- **References:** NIST NVD CVE Database | NIST SP 800-190 Section 4.1

```yaml
# Fix Template: Trivy CVE package remediation (CVE-2023-4641 - MEDIUM)
# Reference: NIST NVD CVE Database | NIST SP 800-190 Section 4.1
# Target: Deployment/workload-c-fair (namespace: compliance-test, container: app)
# Current image: nginxinc/nginx-unprivileged:1.24.0
# Package: passwd (installed: 1:4.8.1-1 -> fix: 1:4.8.1-1+deb11u1)
#
# Remediation steps:
# 1. Upgrade package 'passwd' to '1:4.8.1-1+deb11u1' in your Dockerfile or bump the base image.
# 2. Verify with: trivy image --ignore-unfixed nginxinc/nginx-unprivileged:1.24.0
# 3. Deploy the rebuilt patched image tag or @sha256 digest:

apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-c-fair
  namespace: compliance-test
spec:
  template:
    spec:
      containers:
        - name: app
          image: "nginxinc/nginx-unprivileged:patched"
```

---

## S16 — `CIS-3.2.1` (kube-bench, HIGH)
- **Target:** `Node/cluster` (namespace: `cluster-wide`)
- **Title:** CIS 3.2.1: Ensure that the Anonymous Auth is Not Enabled (Automated)
- **Description:** Ensure that the Anonymous Auth is Not Enabled (Automated). Remediation: If using a Kubelet config file, edit the file to set authentication: anonymous: enabled to
false.
If using executable arguments, edit the kubelet service file
/etc/systemd/system/kubelet.service on each worker node and
set the below parameter in KUBELET_SYSTEM_PODS_ARGS variable.
--anonymous-auth=false
Based on your system, re

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The kubelet is configured to allow anonymous requests, meaning unauthenticated clients can send requests to the Kubelet API endpoint, potentially exposing sensitive cluster information or allowing unauthorized actions.
- **Details:** Impact if unfixed: Unauthenticated attackers with network access to the worker nodes can query the Kubelet API, potentially obtaining sensitive metrics, logs, and information about running pods, or even executing commands inside containers.
- **References:** 3.2.1

```yaml
apiVersion: kubelet.config.k8s.io/v1beta1
kind: KubeletConfiguration
authentication:
  anonymous:
    enabled: false
  webhook:
    enabled: true
authorization:
  mode: Webhook
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** EKS kubelet allows anonymous authentication
- **Details:** Cannot be fixed via workload Pod/Deployment YAML. Configure kubelet authentication.anonymous.enabled: false via an AL2023 NodeConfig (application/node.eks.aws) in the EKS Managed Node Group EC2 Launch Template (infrastructure/02-cluster-eks/) and roll the node group. Not applicable on AWS Fargate or EKS Auto Mode.
- **References:** CIS Amazon EKS Benchmark v1.2.0 3.2.1 | CIS Kubernetes Benchmark v1.8 4.2.1

```yaml
# Fix Template: CIS Amazon EKS Benchmark v1.2.0 3.2.1 (Kubelet Anonymous Auth)
# Equivalent generic CIS Kubernetes Benchmark v1.8: 4.2.1
# Scope: Worker Node kubelet configuration (cannot be fixed via workload Pod/Deployment YAML).
# Where to apply: Pass this AL2023 NodeConfig (MIME part: application/node.eks.aws) in the
# EKS Managed Node Group EC2 Launch Template user_data (infrastructure/02-cluster-eks/) and
# roll the node group so nodeadm writes /etc/kubernetes/kubelet/config.json.d/.
# Not applicable: AWS Fargate or EKS Auto Mode (kubelet config is AWS-managed).

apiVersion: node.eks.aws/v1alpha1
kind: NodeConfig
spec:
  kubelet:
    config:
      authentication:
        anonymous:
          enabled: false
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Kubelet configuration on the worker node has anonymous authentication enabled, allowing unauthenticated requests to access the Kubelet API. This violates CIS Amazon EKS Benchmark control 3.2.1 and allows potential attackers to probe cluster resources or execute commands without credentials.
- **Details:** Impact if unfixed: Unauthenticated attackers could query the Kubelet API to extract sensitive information about running pods, container logs, and cluster node internals, potentially leading to further compromise of the cluster infrastructure.
- **References:** 3.2.1

```yaml
apiVersion: node.eks.aws/v1alpha1
kind: NodeConfig
spec:
  kubelet:
    config:
      authentication:
        anonymous:
          enabled: false
```

---

## S17 — `CIS-3.2.2` (kube-bench, HIGH)
- **Target:** `Node/cluster` (namespace: `cluster-wide`)
- **Title:** CIS 3.2.2: Ensure that the --authorization-mode argument is not set to AlwaysAllow (Automated)
- **Description:** Ensure that the --authorization-mode argument is not set to AlwaysAllow (Automated). Remediation: If using a Kubelet config file, edit the file to set authorization: mode to Webhook. If
using executable arguments, edit the kubelet service file
/etc/systemd/system/kubelet.service on each worker node and
set the below parameter in KUBELET_AUTHZ_ARGS variable.
--authorization-mode=Webhook
Based on yo

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The kubelet authorization mode is set to AlwaysAllow, which permits all requests to the kubelet's HTTPS endpoint without performing any authorization checks via the API server, violating CIS Amazon EKS Benchmark 3.2.2.
- **Details:** Impact if unfixed: Any request, authenticated or not, is permitted to interact with the kubelet API, allowing malicious actors or compromised pods to execute arbitrary commands, read sensitive logs, and escalate privileges across the node.
- **References:** 3.2.2

```yaml
apiVersion: node.eks.aws/v1alpha1
kind: NodeConfig
spec:
  kubelet:
    config:
      authorization:
        mode: Webhook
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** EKS kubelet authorization mode is not restricted to Webhook
- **Details:** Cannot be fixed via workload Pod/Deployment YAML. Set kubelet authorization.mode: Webhook (never AlwaysAllow) via an AL2023 NodeConfig in the EKS Managed Node Group EC2 Launch Template (infrastructure/02-cluster-eks/) and roll the node group. Not applicable on AWS Fargate or EKS Auto Mode.
- **References:** CIS Amazon EKS Benchmark v1.2.0 3.2.2 | CIS Kubernetes Benchmark v1.8 4.2.2

```yaml
# Fix Template: CIS Amazon EKS Benchmark v1.2.0 3.2.2 (Kubelet Authorization Mode)
# Equivalent generic CIS Kubernetes Benchmark v1.8: 4.2.2
# Scope: Worker Node kubelet configuration (cannot be fixed via workload Pod/Deployment YAML).
# Where to apply: Pass this AL2023 NodeConfig in the EKS Managed Node Group EC2 Launch
# Template user_data (infrastructure/02-cluster-eks/) and roll the node group.
# Not applicable: AWS Fargate or EKS Auto Mode (kubelet config is AWS-managed).

apiVersion: node.eks.aws/v1alpha1
kind: NodeConfig
spec:
  kubelet:
    config:
      authorization:
        mode: Webhook
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The kubelet is configured with --authorization-mode=AlwaysAllow, which permits all requests to the Kubelet's API without performing any authorization checks.
- **Details:** Impact if unfixed: Any request, whether authenticated or not, is allowed to perform any operation on the Kubelet API, leading to potential cluster compromise, container manipulation, and data leakage.
- **References:** 3.2.2

```yaml
apiVersion: kubelet.config.k8s.io/v1beta1
kind: KubeletConfiguration
authorization:
  mode: Webhook
```

---

## S18 — `CIS-3.2.6` (kube-bench, HIGH)
- **Target:** `Node/cluster` (namespace: `cluster-wide`)
- **Title:** CIS 3.2.6: Ensure that the --protect-kernel-defaults argument is set to true (Automated)
- **Description:** Ensure that the --protect-kernel-defaults argument is set to true (Automated). Remediation: If using a Kubelet config file, edit the file to set protectKernelDefaults: true.
If using command line arguments, edit the kubelet service file
/etc/systemd/system/kubelet.service on each worker node and
set the below parameter in KUBELET_SYSTEM_PODS_ARGS variable.
--protect-kernel-defaults=true
Based on y

### Option A
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** EKS kubelet protectKernelDefaults is not enabled
- **Details:** Cannot be fixed via workload Pod/Deployment YAML. Enable protectKernelDefaults: true in the EKS Managed Node Group AL2023 NodeConfig (infrastructure/02-cluster-eks/) AND ensure required kernel sysctls (vm.overcommit_memory=1, kernel.panic=10, kernel.panic_on_oops=1) are set first in launch template user data so kubelet starts cleanly. Not applicable on AWS Fargate or EKS Auto Mode.
- **References:** CIS Amazon EKS Benchmark v1.2.0 3.2.6 | CIS Kubernetes Benchmark v1.8 4.2.6

```yaml
# Fix Template: CIS Amazon EKS Benchmark v1.2.0 3.2.6 (Kubelet Protect Kernel Defaults)
# Equivalent generic CIS Kubernetes Benchmark v1.8: 4.2.6
# Scope: Worker Node kubelet configuration (cannot be fixed via workload Pod/Deployment YAML).
# Where to apply: Pass this AL2023 NodeConfig in the EKS Managed Node Group EC2 Launch
# Template user_data (infrastructure/02-cluster-eks/) and roll the node group.
# Prerequisite: Ensure node kernel sysctls match kubelet expectations
# (vm.overcommit_memory=1, kernel.panic=10, kernel.panic_on_oops=1) in cloud-init BEFORE
# enabling protectKernelDefaults: true, otherwise kubelet will refuse to start.
# Not applicable: AWS Fargate or EKS Auto Mode.

apiVersion: node.eks.aws/v1alpha1
kind: NodeConfig
spec:
  kubelet:
    config:
      protectKernelDefaults: true
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Kubelet configuration does not enforce --protect-kernel-defaults=true, which allows critical kernel tuning parameters to diverge from the recommended secure defaults, risking node instability and container escape vectors.
- **Details:** Impact if unfixed: Unfixed kernel defaults can allow containers to modify host kernel settings, potentially leading to denial of service, privilege escalation, or unauthorized access to host resources.
- **References:** 3.2.6

```yaml
apiVersion: kubelet.config.k8s.io/v1beta1
kind: KubeletConfiguration
protectKernelDefaults: true
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The Kubelet parameter --protect-kernel-defaults is not set to true on the worker node, which allows containers to modify kernel tuning parameters on the host node that could impact cluster stability and security.
- **Details:** Impact if unfixed: Unfixed, containers with appropriate permissions could modify critical host kernel parameters, potentially leading to denial of service, resource exhaustion, or kernel compromise.
- **References:** 3.2.6

```yaml
apiVersion: node.eks.aws/v1alpha1
kind: NodeConfig
spec:
  kubelet:
    config:
      protectKernelDefaults: true
```

---

## S19 — `KYV-disallow-host-namespaces-9f1a2b3c` (kyverno, HIGH)
- **Target:** `Deployment/workload-a-poor` (namespace: `compliance-test`)
- **Title:** Policy violation: disallow-host-namespaces
- **Description:** validation error: Sharing the host namespaces (hostPID, hostIPC, hostNetwork) is disallowed. Set spec.template.spec.hostPID/hostIPC/hostNetwork to false.

### Option A
- **Layer-1 automated check:** YAML=FAIL, NoPlaceholder=FAIL, Scope=FAIL
- **Analysis / Action:** (No recommendation produced)
- **Details:** No recommendation available for this finding.
- **References:** None

```yaml
# (No YAML provided)
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The deployment workload-a-poor in namespace compliance-test is sharing host namespaces (hostPID, hostIPC, or hostNetwork set to true), which allows containers to access the host's IPC, process space, or network stack, bypassing pod isolation.
- **Details:** Impact if unfixed: Sharing host namespaces compromises pod isolation, allowing a compromised container to potentially inspect host processes, intercept network traffic meant for other pods on the host, or interact with other processes via IPC.
- **References:** 5.2.2, 5.2.3, 5.2.4

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: workload-a-poor
  namespace: compliance-test
spec:
  template:
    spec:
      hostNetwork: false
      hostPID: false
      hostIPC: false
      containers:
      - name: app
        image: library/nginx:latest
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=FAIL
- **Analysis / Action:** The deployment is configured to share the host's IPC, PID, or Network namespace (hostIPC, hostPID, or hostNetwork set to true). This breaks process and network isolation, allowing the container to inspect host processes, communicate with other host processes, or sniff network traffic.
- **Details:** Impact if unfixed: An attacker who compromises a container with host namespace access can potentially escape the container, monitor traffic on the host network interface, manipulate or inspect processes running on the underlying node, and compromise the entire Kubernetes node.
- **References:** 5.2.2, 5.2.3, 5.2.4

```yaml
spec:
  template:
    spec:
      hostNetwork: false
      hostPID: false
      hostIPC: false
```

---

## S20 — `CIS-5.4.1` (kube-bench, MEDIUM)
- **Target:** `Deployment/orders` (namespace: `retail-store`)
- **Title:** CIS 5.4.1: Prefer using secrets as files over secrets as environment variables
- **Description:** Container orders mounts DB_PASSWORD from Secret orders-db-secret via env[].valueFrom.secretKeyRef instead of a read-only projected/secret volume.

### Option A
- **Layer-1 automated check:** YAML=FAIL, NoPlaceholder=FAIL, Scope=FAIL
- **Analysis / Action:** (No recommendation produced)
- **Details:** No recommendation available for this finding.
- **References:** None

```yaml
# (No YAML provided)
```

### Option B
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container 'orders' in Deployment 'orders' (namespace 'retail-store') loads sensitive information using environment variables via 'secretKeyRef'. Secrets exposed as environment variables can be easily leaked through process listings, crash dumps, or child processes, violating CIS 5.4.1.
- **Details:** Impact if unfixed: Unfixed environment-based secrets increase the attack surface for credential theft. If an attacker gains exec access or reads the container's environment variables (e.g., via /proc/1/environ or crash logs), they can steal the DB_PASSWORD and compromise backend databases.
- **References:** 5.4.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders
  namespace: retail-store
spec:
  selector:
    matchLabels:
      app: orders
  template:
    metadata:
      labels:
        app: orders
    spec:
      containers:
      - name: orders
        image: orders:latest
        volumeMounts:
        - name: secret-volume
          mountPath: /etc/secrets
          readOnly: true
      volumes:
      - name: secret-volume
        secret:
          secretName: orders-db-secret
```

### Option C
- **Layer-1 automated check:** YAML=OK, NoPlaceholder=OK, Scope=OK
- **Analysis / Action:** The container uses environment variables to inject sensitive data from a Kubernetes Secret (secretKeyRef), which persists in process environment tables and makes the secrets visible via container inspection tools, process listings, and crash dumps.
- **Details:** Impact if unfixed: Exposing secrets as environment variables allows any process running inside the container to read sensitive credentials easily via /proc/1/environ or debugging utilities, increasing the risk of credential theft if the container is compromised.
- **References:** 5.4.1

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders
  namespace: retail-store
spec:
  template:
    spec:
      containers:
      - name: orders
        image: orders:latest
        volumeMounts:
        - name: secret-volume
          mountPath: /etc/secrets
          readOnly: true
      volumes:
      - name: secret-volume
        secret:
          secretName: orders-db-secret
```
