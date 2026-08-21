# Architectural Report 04: Infrastructure, Operations, & Reliability Analysis

This report outlines the infrastructure orchestration, messaging pipelines, security protocols, disaster recovery strategies, and operational observability required to run the SmartClass platform in production.

---

## 1. Kubernetes Orchestration & Node Pool Strategy

To run GPU-intensive computer vision workloads alongside traditional web applications, the platform uses a managed Kubernetes cluster (EKS/GKE) with specialized worker node pools:

```
Kubernetes Cluster Node Pool Strategy:
┌────────────────────────────────────────────────────────────────────────┐
│ Cluster: EKS / GKE 1.30+                                               │
├───────────────────────────────────┬────────────────────────────────────┤
│ 1. general-cpu-pool               │ 2. gpu-inference-pool              │
│   - Specs: m6i.2xlarge (8vCPU, 32G)│   - Specs: g5.2xlarge (1 x L4 GPU)  │
│   - Nodes: 5 to 30 (HPA scaled)    │   - Nodes: 3 to 40 (HPA on GPU depth)│
│   - Tasks: FastAPI, Kafka consumers│   - Tasks: Triton Model Server     │
├───────────────────────────────────┴────────────────────────────────────┤
│ 3. gpu-training-pool (Autoscaled to 0 when idle)                       │
│   - Specs: g5.4xlarge (1 x A10G/L4 GPU)                                │
│   - Tasks: Periodic LVFace fine-tuning & calibration validation checks     │
└────────────────────────────────────────────────────────────────────────┘
```

### Auto-Scaling (HPA) Metrics
* **CPU Services:** Scale on average CPU utilization ($>70\%$).
* **GPU Inference:** Scale on custom Prometheus metrics tracking Triton Queue Depth ($>200\text{ms}$ wait time) and GPU Core Utilization ($>80\%$). This ensures that during class-change periods (high concurrency), worker nodes scale up in advance, and scale down when classes begin.

---

## 2. Streaming Infrastructure: Redis Streams vs. Apache Kafka

### Redis Streams (Current)
* **Mechanism:** Edge nodes push events to a local Redis Stream; a central python script (`redis_consumer.py`) polls and processes messages.
* **Limitations:**
  * **No Partitioning:** Redis Streams cannot partition streams natively to guarantee consumer group scaling without coordination code.
  * **Limited Replay Buffer:** Storing historical stream data consumes high-cost RAM.
  * **Rebalance Failures:** If the consumer worker crashes, managing message ownership transfer is fragile.

### Apache Kafka (Target V0 & V1 - Recommended)
* **Mechanism:** Managed Apache Kafka (AWS MSK / Confluent Cloud).
* **Kafka Architecture Benefits:**
  1. **Topic Partitioning:** The `raw_frames` topic is partitioned by `camera_id` (e.g. 64 partitions). Downstream detection workers scale horizontally up to 64 replicas, with Kafka handling consumer group rebalancing automatically.
  2. **Audit & Replay:** Disk-backed storage allows keeping a 30-day log on the `attendance_events` topic. If the main database experiences an outage, Kafka offsets can be replayed to backfill data without losing events.
  3. **Strict Schema Enforce:** Integrated with Schema Registry to prevent structural regression during pipeline deployments.

```
Kafka Topic & Partition Topology:
[Edge Site Tunnel] ────► [Media Gateway]
                             │
                             ▼ (raw_frames topic)
┌───────────────────────────────────────────────────────────┐
│ Kafka Partition 1 (cam-1) ──► GPU Detector Worker Pod 1   │
│ Kafka Partition 2 (cam-2) ──► GPU Detector Worker Pod 2   │
│ Kafka Partition 3 (cam-3) ──► GPU Detector Worker Pod 3   │
└───────────────────────────────────────────────────────────┘
```

---

## 3. End-to-End Security Architecture

The production cloud architecture shifts security from application-level software checks to a hardened cloud fabric:

```
Platform Security Controls:
┌────────────────────────────────────────────────────────────────────────┐
│ API Gateway (Kong) / WAF                                               │
│   - JWT Auth, OTP Verification, Rate Limiting, CORS Guards             │
├────────────────────────────────────────────────────────────────────────┤
│ Service Mesh (Linkerd)                                                 │
│   - Strict Mutual TLS (mTLS) between all Pods                          │
├────────────────────────────────────────────────────────────────────────┤
│ Key Management System (KMS) & Secrets Manager                          │
│   - Envelope Encryption for S3/GCS, RDS, Redis, & DB Secrets           │
└────────────────────────────────────────────────────────────────────────┘
```

* **Data-at-Rest Encryption:** Handled at the infrastructure layer via KMS. Database volumes and S3 storage are encrypted using envelope encryption. Plaintext copies of face coordinates or indices never exist on disk, addressing the DPDP compliance gaps found in the current system.
* **Secrets Management:** Environment variables are strictly prohibited. Application pods pull passwords and API keys from Secrets Manager via Kubernetes Secrets Store CSI Driver.
* **Transport Encryption:** External connections are terminated at the API Gateway. Internal service-to-service communication is encrypted using Linkerd's zero-config mTLS.

---

## 4. Disaster Recovery & Failover Strategy

To guarantee continuous operation during cloud region outages, a Warm Standby DR posture is established:

```
Active-Passive Cross-Region DR Architecture:
┌─────────────────────────────┐           ┌─────────────────────────────┐
│ Region A: ap-south-1 (Act)  │           │ Region B: ap-southeast-1    │
│                             │           │ (Warm Standby)              │
│ - Live EKS Cluster          │           │ - Cold EKS Cluster (Scale 0)│
│ - PostgreSQL Primary        │──(Async)─▶│ - PostgreSQL Read Replica   │
│ - S3 Bucket (Active)        │──(CRR)───▶│ - S3 Backup Replication     │
└─────────────────────────────┘           └─────────────────────────────┘
                                                      ▲
                                                      │ (Manual Promotion)
                                                  [DNS Switch]
```

### DR Metrics
* **Recovery Point Objective (RPO):** 5 minutes (governed by S3 replication lag and PostgreSQL replication latency).
* **Recovery Time Objective (RTO):** 30 minutes (time to promote Postgres replica, scale EKS node pools, and redirect DNS).
* *Failover Policy:* Region failover is strictly manual. Automated DNS failovers can trigger split-brain states if the primary region experiences brief network degradation rather than a total outage.

---

## 5. Observability and Monitoring

The monitoring stack shifts from single-node metrics to centralized, distributed telemetry:

```
Unified Telemetry Triad:
               ┌──────────────────────┐
               │ Prometheus / Grafana │ (Metrics: FPS, GPU temp, latency)
               └──────────┬───────────┘
                          │
          ┌───────────────┴───────────────┐
          ▼                               ▼
  ┌──────────────┐                 ┌──────────────┐
  │ Loki / Grafana│                 │ OpenTelemetry│ (Distributed Traces:
  │ (Log Aggreg.)│                 │ / Tempo      │  Frame-to-Ledger path)
  └──────────────┘                 └──────────────┘
```

* **Tracing (Tempo & OpenTelemetry):** A unique trace ID is generated at the edge camera bridge and injected into the Kafka message headers. This trace ID follows the frame through detection, recognition, vector search, evidence fusion, and database commit. Engineers can visualize the exact latency contribution of each microservice.
* **Alerting Rules:** Trigger Slack/PagerDuty incidents on:
  * Frame Drop Rate $>1\%$ over a 60-second window.
  * Kafka Consumer Lag $>1000$ messages.
  * Model drift anomalies (TAR dropping below $95\%$ on the benchmark dataset).

---

## 6. Deployments: GitOps vs. Current OTA Scripts

### Current OTA Shell Script
The current system updates containers using `ota_update.sh` on the edge node.
* *Drawbacks:* The script runs imperatively. It triggers updates from a script, lacks central rollback orchestration, and requires edge nodes to be individually reachable via network channels.

### GitOps Workflow via ArgoCD (Recommended)
In the cloud architecture, deployments are managed declaratively:
1. **Source Control:** Developers commit code changes or helm chart updates to Git.
2. **CI Pipeline:** GitHub Actions builds the Docker container, executes unit tests, runs security scans, and pushes the image to GitHub Container Registry (GHCR).
3. **GitOps Promotion:** The CI pipeline updates the image tag in a separate Git deployment repository.
4. **ArgoCD Reconciliation:** ArgoCD running in the K8s cluster detects the drift between Git and the live cluster state, executes a canary rollout, runs health checks, and automatically rolls back if the application fails to start.

```
GitOps CI/CD Pipeline:
[Developer Commit] ──► [GitHub Actions CI] ──► [Push Image to GHCR]
                                                     │
                                                     ▼ (Update Git Manifest)
[ArgoCD Reconciliation] ◄──(Sync State)──► [K8s Cluster Deploy] ◄── [Git Config Repo]
```

---

## 7. Operational Recommendation

To minimize infrastructure maintenance while maximizing system availability:
1. **Standardize on Kubernetes 1.30+ and ArgoCD** to manage configuration drift.
2. **Utilize AWS MSK or Confluent Cloud** for Kafka management, offloading cluster coordination workloads.
3. **Deploy Loki and Tempo** alongside Prometheus to establish deep observability.
