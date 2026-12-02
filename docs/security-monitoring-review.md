# EdgeRelay – Security & Monitoring Review

**Project:** EdgeRelay – Offline-First Software Delivery Network
**Review Date:** 2 December 2026
**Review Type:** Read-only Security and Monitoring Audit
**Status:** Audit in progress – remediation not yet applied

---

## 1. Executive Summary

A read-only security and monitoring review was performed across
the EdgeRelay AWS deployment, Docker containers, FastAPI application,
GitHub Actions deployment workflow, and Kubernetes monitoring stack.

Several existing security controls were verified. The review also
identified security weaknesses that should be addressed before
production use with sensitive data or untrusted users.

No security remediation changes were applied during this audit.

## 2. AWS Security Review

### 2.1 Security Group

Security Group: `EdgeRelay-SG`

Findings:
- HTTP port 80 is publicly accessible.
- HTTPS port 443 is allowed, but no HTTPS listener was detected.
- SSH port 22 is restricted to the user's current public IP `/32`.
- Outbound traffic allows all destinations and protocols.

Recommendations:
- Configure HTTPS and TLS before production use.
- Keep SSH restricted to trusted source IP addresses.
- Review outbound rules according to application requirements.

### 2.2 IAM and Instance Metadata

Findings:
- EC2 uses `EdgeRelay-EC2-SSM-Role`.
- Attached managed policy: `AmazonSSMManagedInstanceCore`.
- No inline policies were found.
- IMDSv2 is enforced (`HttpTokens: required`).

Assessment:
The inspected role configuration appears reasonably scoped.
A complete effective-permissions review is still required before
certifying least privilege.

### 2.3 EBS Encryption

Finding:
- Root EBS volume is 20 GB gp3.
- Encryption is disabled.

Recommendation:
Plan an encrypted snapshot and replacement-volume migration.
Perform backups, recovery validation, and an approved maintenance
window before changing the production volume.

## 3. Docker Security Review

Positive findings:
- Backend container is not directly published on the host.
- Containers are not running in privileged mode.
- Default Docker AppArmor and seccomp protections are active.
- Database and release storage use separate Docker volumes.
- Nginx configuration is mounted read-only.

Hardening opportunities:
- Backend and Nginx containers run as root.
- Root filesystems are writable.
- Linux capabilities are not explicitly dropped.
- Backend image uses the mutable `latest` tag.
- Nginx exposes HTTP on host port 80.

Recommendations:
- Evaluate non-root container execution.
- Drop unnecessary Linux capabilities.
- Test read-only root filesystem compatibility.
- Pin production images to immutable versions or digests.
- Configure HTTPS.

## 4. EdgeRelay API Security Review

Finding: Authentication and authorization mechanisms were not
identified in the inspected FastAPI routes.

Observed concerns:
- API routes do not declare authentication dependencies.
- Node identifiers supplied by callers are not proof of identity.
- Delivery-job operations rely on identifiers and state checks
  without authenticated caller identity.
- Release and node operations require access-control protection.

Risk:
Unauthorized users may be able to access or modify application
resources if they can reach the API.

Priority: High

Recommendations:
- Implement authenticated API access.
- Introduce node identity verification.
- Enforce authorization for release, node, and delivery-job actions.
- Protect package downloads and completion/failure operations.
- Add security tests for unauthorized requests and privilege boundaries.
- Review rate limiting and upload validation.

## 5. Kubernetes Security Review

### 5.1 Cluster Health

Observed:
- Minikube node: Ready.
- EdgeRelay monitoring application: 2/2 pods Running.
- Prometheus: 2/2 containers Running.
- Grafana: 3/3 containers Running.
- Alertmanager: 2/2 containers Running.
- Metrics Server: Running.

### 5.2 Service Exposure

Observed:
- Grafana Service: ClusterIP.
- Prometheus Service: ClusterIP.
- Alertmanager Service: ClusterIP.
- No Kubernetes Ingress resources were found.
- EdgeRelay application Service uses NodePort 30007.

Assessment:
Monitoring services are not directly exposed through public
LoadBalancer or NodePort services in the inspected cluster.
ClusterIP does not provide authentication or network isolation.

### 5.3 Grafana Authentication

Test:
Unauthenticated request to `/api/org` returned HTTP 401.

Assessment:
Authentication is required for the tested Grafana API endpoint.

### 5.4 Grafana RBAC

Finding:
The `prometheus-grafana` ServiceAccount is bound to
`prometheus-grafana-clusterrole`.

Observed permissions:
- ConfigMaps: get, list, watch.
- Secrets: get, list, watch.

Authorization checks confirmed:
- Listing Secrets across all namespaces: allowed.
- Reading Secrets in `kube-system`: allowed.
- Listing ConfigMaps across all namespaces: allowed.

Priority: High

Risk:
If the Grafana workload or its ServiceAccount token is compromised,
an attacker may be able to read Secrets from other namespaces.

Recommendations:
- Determine the exact permissions required by Grafana sidecars.
- Restrict sidecar discovery to required namespaces.
- Evaluate namespace-scoped Roles and RoleBindings.
- Remove unnecessary Secret permissions where supported.
- Apply changes through the Helm-managed configuration.
- Verify dashboard and datasource provisioning after remediation.

No Secret values were retrieved during this audit.

### 5.5 Grafana Pod Security

Positive findings:
- Grafana runs as UID 472.
- `runAsNonRoot: true`.
- `allowPrivilegeEscalation: false`.
- All Linux capabilities are dropped.
- `privileged: false`.
- Seccomp profile uses RuntimeDefault.

Hardening opportunities:
- ServiceAccount token automount is enabled.
- Container resource requests and limits are not configured.
- NetworkPolicies are absent.

Recommendations:
- Verify whether Grafana and its sidecars require Kubernetes API tokens.
- Disable unnecessary token mounting after testing.
- Configure appropriate CPU and memory requests/limits.
- Introduce tested NetworkPolicies.

### 5.6 Prometheus

Test:
Unauthenticated request to
`/api/v1/status/buildinfo` returned HTTP 200.

Assessment:
The tested API endpoint responds without authentication.
The Kubernetes Service is ClusterIP, but internal workloads may
be able to reach it.

Recommendations:
- Review Prometheus web authentication and TLS options.
- Restrict access to trusted monitoring components.
- Use NetworkPolicies where supported.
- Verify API access after remediation.

### 5.7 Alertmanager

Observed:
- Alertmanager Service is ClusterIP.
- Unauthenticated `/api/v2/status` returned HTTP 200.
- Health endpoint `/-/healthy` returned HTTP 200.

Assessment:
The tested status API responds without authentication.
Direct public exposure was not identified through the Kubernetes
Service configuration.

Recommendations:
- Review Alertmanager authentication and TLS configuration.
- Restrict access to trusted monitoring components.
- Apply and test NetworkPolicies.

## 6. GitHub Actions and Deployment Security

Positive findings:
- Workflow uses GitHub OIDC for AWS authentication.
- No long-term AWS access-key references were identified in
  the inspected workflow.
- OIDC trust policy matches the configured repository and main branch.
- SSM deployment access is scoped to the EdgeRelay EC2 instance
  and the AWS-RunShellScript document.

Hardening opportunities:
- GitHub Actions dependencies are referenced by version tags
  rather than immutable commit SHAs.
- Additional review of deployment-role effective permissions
  and workflow supply-chain security is recommended.

## 7. Priority Remediation Plan

| Priority | Finding | Recommended action |
|---|---|---|
| High | API authentication missing | Implement authentication and authorization |
| High | Grafana cluster-wide Secret permissions | Restrict RBAC |
| High | HTTP-only application deployment | Configure HTTPS/TLS |
| Medium | Prometheus unauthenticated API | Restrict and protect API access |
| Medium | Alertmanager unauthenticated API | Restrict and protect API access |
| Medium | EBS encryption disabled | Plan encrypted-volume migration |
| Medium | Kubernetes NetworkPolicies absent | Design and test network isolation |
| Medium | Containers run as root | Evaluate non-root execution |
| Medium | Writable container root filesystem | Test read-only filesystem |
| Medium | Grafana token automount enabled | Verify necessity and restrict |
| Medium | No container resource limits | Configure requests and limits |
| Low/Medium | Mutable Docker image tag | Pin immutable image versions |
| Low/Medium | GitHub Actions tags not SHA-pinned | Pin trusted action commit SHAs |

Priorities are preliminary and should be confirmed against the
actual deployment threat model and exposure.

## 8. Audit Limitations

- This was a read-only review; no remediation was applied.
- Prometheus and Alertmanager API tests were performed through
  temporary local port-forwarding.
- Grafana authentication was tested on one API endpoint.
- No penetration test or external vulnerability scan was performed.
- No complete Kubernetes RBAC review of every workload was performed.
- No complete IAM effective-permissions certification was performed.
- EBS encryption remediation was not attempted.
- HTTPS deployment and certificate configuration were not tested.
- Application authentication is not implemented or validated yet.

## 9. Overall Conclusion

EdgeRelay has several useful baseline controls, including IMDSv2,
restricted SSH access, GitHub OIDC deployment authentication,
non-privileged Docker containers, and hardened Grafana container
security settings.

However, API authentication, Grafana RBAC scope, monitoring API
access controls, HTTPS, EBS encryption, and Kubernetes network
isolation require further work.

The project should not be considered production-secure until the
high-priority findings are addressed and regression-tested.

**Current status:** Security audit findings documented;
remediation pending.
