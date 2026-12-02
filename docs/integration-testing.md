# EdgeRelay – Integration Testing Report

**Date:** 2 December 2026

**Project:** EdgeRelay – Offline-First Software Delivery Network

## 1. Objective

Validate the integration of the EdgeRelay backend, release delivery workflow, Edge Node Agent, Docker deployment, AWS EC2 environment, and supporting Kubernetes monitoring infrastructure.

## 2. Automated Application Tests

**Environment:** Python 3.14, pytest 9.2.0

**Command:** `python -m pytest -q`

**Result:** 50 passed, 0 failed, 1 deprecation warning.

Test areas:
- Application health
- Release creation and retrieval
- Node registration and status
- Pending delivery jobs
- Delivery job creation
- Package downloads
- Delivery completion
- Delivery failure and retry

Direct invocation using `.venv/bin/pytest -q` failed during collection because the project package was not resolved on the import path. Running `.venv/bin/python -m pytest -q` resolved the import issue and all tests passed.

A Starlette TestClient deprecation warning concerning `httpx` remains for future dependency maintenance.

## 3. AWS EC2 Integration Tests

The following workflows were successfully verified against the deployed EdgeRelay service:

| Test | Result |
|---|---|
| Health endpoint through Nginx | PASS |
| Release upload and metadata retrieval | PASS |
| SHA-256 release verification | PASS |
| Node registration and heartbeat | PASS |
| Pending delivery job retrieval | PASS |
| Package download and checksum comparison | PASS |
| Delivery completion reporting | PASS |
| Failure reporting and retry | PASS |
| Actual one-shot Edge Node Agent processing | PASS |

Two test releases and two delivery jobs were created. Both jobs reached the completed state. The second job completed after a simulated failure and retry.

The actual Edge Node Agent was loaded for one-shot processing with the AWS server URL and test node ID. Package download, SHA-256 verification, and completion reporting succeeded. The original agent source file was not modified for this test.

## 4. Docker and Docker Compose Integration

Verified on the AWS EC2 deployment:

- Docker Compose configuration validation succeeded.
- Backend and Nginx containers reported healthy status.
- Both containers were connected to the `edgerelay_default` network.
- Nginx successfully reached the backend health endpoint.
- Backend database and release storage volumes were mounted.
- Database records were present: 2 releases, 1 node, and 2 delivery jobs.
- Both stored release packages matched the expected SHA-256 checksum.

**Limitation:** Container restart/recreation persistence was not tested. Live production containers were not restarted for this test.

## 5. Kubernetes Integration Tests

The existing Minikube cluster was inspected and tested:

- Minikube node reported Ready.
- Existing application deployment reported 2/2 available replicas.
- Application service proxy returned the expected application response.
- Application health endpoint returned healthy.
- Metrics Server addon was enabled and became Ready.
- Metrics APIService reported Available=True.
- `kubectl top nodes` returned CPU and memory usage.
- `kubectl top pods -n kube-system` returned resource usage.

## 6. Prometheus and Grafana

Successfully verified:

- Prometheus health endpoint.
- Grafana health endpoint and database status.
- Prometheus query API.
- Node CPU metrics collection.
- Active scrape target status.

Scrape target summary:

- 17 active targets
- 14 targets UP
- 3 targets DOWN

The three unavailable targets were:

- kube-controller-manager
- kube-scheduler
- kube-etcd

Investigation confirmed that their metrics endpoints were bound to localhost inside the Minikube control-plane environment, while Prometheus was attempting to scrape the node IP. The corresponding control-plane pods were Running and Ready.

These targets remain a documented monitoring limitation. Their bind addresses were not changed.

## 7. Known Limitations and Follow-up

1. Three Minikube control-plane scrape targets remain unavailable because their metrics endpoints are localhost-bound.
2. Docker volume mounts, database records, package files, and checksums were verified, but restart/recreation persistence was not tested.
3. One Starlette TestClient deprecation warning remains.
4. Grafana previously reported an Elasticsearch plugin update permission error. Its current health endpoint succeeded; plugin maintenance should be reviewed separately.
5. Metrics Server was enabled successfully during this test. This is a Minikube cluster configuration change.

## 8. Final Assessment

The automated application test suite passed all 50 tests.

The AWS release-delivery workflow, actual one-shot Edge Node Agent processing, Docker service communication, Kubernetes application service, Prometheus and Grafana health checks, and Kubernetes Metrics API were successfully verified.

The limitations listed above remain open and are not represented as passed tests.

**Integration Testing Assessment:** Major integration workflows passed; documented monitoring and persistence limitations remain.
