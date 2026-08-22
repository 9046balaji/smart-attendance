# Architectural Report 05: Comprehensive End-to-End System Architecture

This report presents the complete, detailed system architecture diagram for **SmartClass Target V1**. It maps out the network topology, streaming ingestion, GPU inference services, persistence layer, and control plane integrations.

---

## 1. Complete System Architecture Diagram (ASCII Specification)

```
=======================================================================================================================
                                          CAMPUS EDGE LAYER (1 TO 300 CLASSROOMS)
=======================================================================================================================
  [ RTSP Camera 001 ] ---+
  [ RTSP Camera 002 ] ---+---> [ thin Edge Relay Node ] === (WireGuard VPN Tunnel) ===> [ Cloud Network Ingress ]
  [ RTSP Camera ... ] ---+     (h.264 streaming, no local inference)
  [ Guided Video kiosk ] -----+
  
=======================================================================================================================
                                        CLOUD NETWORK INGRESS & FRAME BUFFER
=======================================================================================================================
                                                      |
                                                      v
                                        [ Cloud Network Ingress ]
                                                      | (RTSP/SRT protocol)
                                                      v
                                           [ MediaMTX Gateway ]
                                                      |
                                                      v
                                         [ Kafka Frame Producer ]
                                                      | (Publish payload: camera_id, timestamp, frame_ref)
                                                      v
   +---------------------------------------------------------------------------------------------------------------+
   |                      APACHE KAFKA TOPIC LAYER (Managed MSK Cluster, partitioned by camera_id)                 |
   +---------------------------------------------------------------------------------------------------------------+
   |                                                                                                               |
   |   (Topic: raw_frames) ----------------------> (Topic: tracked_faces) --------------------> (Topic: verified_faces) |
   |            |                                            ^                                            |        |
   |            |                                            |                                            |        |
   |   (Topic: embeddings) <------------------- (Topic: candidate_matches) <------------------ (Topic: attendance_events) |
   |                                                                                                               |
   +------------|--------------------------------------------^--------------------------------------------^--------+
                |                                            |                                            |
================|============================================|============================================|============
                |                                            |                                            |
   +------------v--------------------------------------------+--------------------------------------------+--------+
   |                     KUBERNETES (EKS/GKE) GPU & CPU POD WORKER POOLS (Autoscaled via HPA)                      |
   +---------------------------------------------------------------------------------------------------------------+
   |                                                                                                               |
   |  [ DETECTION & TRACKING GPU POOL ] (Consumes: raw_frames)                                                     |
   |     |---> gRPC Batch Request ---> [ Triton Inference Server ] ===> Runs: SCRFD Detector                       |
   |     |<--- Bounding Box & Kps <--- [ Triton Inference Server ]                                                 |
   |     |---> Extract BoT-SORT Descriptors ---> [ Triton Inference Server ]                                       |
   |     |---> Update Track History <====> [ Redis Track State Cache ] (Shared Cluster, TTL 30s)                   |
   |     |---> Publish Tracked Face Crops =====> (Topic: tracked_faces)                                            |
   |                                                                                                               |
   |  [ QUALITY & LIVENESS GPU POOL ] (Consumes: tracked_faces)                                                    |
   |     |---> Blur, Exposure, Pose Score, & MiniFASNet PAD Liveness ---> [ Triton Inference Server ]              |
   |     |---> If Spoof/Fail =====> Publish to (Topic: review_events) ---> Saved to [ Postgres review_queue ]       |
   |     |---> If Verified ======> Publish Face Crop Vector Data ======> (Topic: verified_faces)                  |
   |                                                                                                               |
   |  [ ENSEMBLE RECOGNITION GPU POOL ] (Consumes: verified_faces)                                                 |
   |     |---> Extract Embeddings ---> [ Triton: ArcFace (CNN) + AdaFace (CNN) + MobileFace + LVFace (ViT) ]      |
   |     |---> Compute Consensus & Normalize 512-D Vectors                                                         |
   |     |---> Publish Embedding Tuples =====> (Topic: embeddings)                                                 |
   |                                                                                                               |
   |  [ VECTOR SEARCH CPU POOL ] (Consumes: embeddings)                                                            |
   |     |---> Read Section ID Config & Query Database Roster                                                      |
   |     |---> Execute pgvector Inner Product Search <====> [ PostgreSQL Database (Section-Partitioned Table) ]    |
   |     |---> Publish Similarity & Match Records ======> (Topic: candidate_matches)                               |
   |                                                                                                               |
   |  [ STATEFUL EVIDENCE FUSION POOL ] (Consumes: candidate_matches)                                              |
   |     |---> Accumulate track scores in Local RocksDB State Store                                                |
   |     |---> Periodically checkpoint RocksDB States (every 60s) =====> [ Amazon S3 / GCS buckets ]               |
   |     |---> If Cumulative Score >= Threshold =====> Publish final record => (Topic: attendance_events)          |
   |                                                                                                               |
   |  [ IDEMPOTENT INGESTION WORKER POOL ] (Consumes: attendance_events)                                           |
   |     |---> Execute Transaction: INSERT ... ON CONFLICT DO UPDATE =====> [ PostgreSQL Relational Ledger ]       |
   |                                                                                                               |
   +---------------------------------------------------------------------------------------------------------------+
                                                                                                        ^
========================================================================================================|==============
                                          APIs & CONTROL PLANE LAYER                                    |
========================================================================================================|==============
  [ Admin / Faculty Web Portal ] ---+                                                                   |
  [ Student Mobile Client App  ] ---+---> [ Kong API Gateway / WAF ]                                    |
                                                      | (Rate Limiting, Routing, JWT validation)        |
                                                      v                                                 |
                                         [ FastAPI Service Replicas ]                                   |
                                           |---> Read/Write Student Rosters & Timetables => [ Postgres ]|
                                           |---> Manage Session Tokens & Rate limits =====> [ Redis ]   |
                                           |---> Read Live Verification Thresholds ======> [ Config ] --+
                                                                                              (Polled by Fusion Pool)
```

---

## 2. Complete System Architecture Diagram (Mermaid Specification)

```mermaid
graph TB
    %% ─────────────────────────────────────────────────────────────────
    %% 1. SITE LAYER (EDGE)
    %% ─────────────────────────────────────────────────────────────────
    subgraph Campus_Sites ["Campus Edge (1 to 300 Classrooms)"]
        Cam1["RTSP Camera 1"] -->|RTSP Stream| Relay["Thin Edge Relay (WireGuard/VPN)"]
        Cam2["RTSP Camera 2"] -->|RTSP Stream| Relay
        EnrollKiosk["Enrollment Kiosk"] -->|Guided Video Upload| Relay
    end

    %% ─────────────────────────────────────────────────────────────────
    %% 2. INGESTION LAYER
    %% ─────────────────────────────────────────────────────────────────
    subgraph Ingest_Layer ["Cloud Ingestion Layer"]
        Relay -->|RTSP/SRT over VPN| MediaGW["MediaMTX Gateway / KVS"]
        MediaGW -->|Sampled Frames| FrameProd["Kafka Frame Producer"]
    end

    %% ─────────────────────────────────────────────────────────────────
    %% 3. MESSAGE BUS
    %% ─────────────────────────────────────────────────────────────────
    subgraph Msg_Bus ["Event Stream Bus (Apache Kafka / MSK)"]
        FrameProd -->|Publish| TopicRaw["Topic: raw_frames - Keyed: camera_id"]
    end

    %% ─────────────────────────────────────────────────────────────────
    %% 4. INFERENCE POOLS & TRITON SERVERS
    %% ─────────────────────────────────────────────────────────────────
    subgraph Inference_Services ["GPU Inference Pools (K8s Autoscaled)"]
        TopicRaw -->|Consume| DetPool["Detection & Tracking GPU Pool"]
        
        %% Triton Connections
        DetPool -->|gRPC Batch Request| Triton["NVIDIA Triton Inference Server"]
        
        subgraph Triton_Models ["Triton Model Repository"]
            Triton --> ModelDet["SCRFD Face Detector"]
            Triton --> ModelReID["BoT-SORT-ReID Descriptor"]
            Triton --> ModelPAD["MiniFASNet Liveness"]
            Triton --> ModelEnsemble["Ensemble: AdaFace / ArcFace / MobileFaceNet / LVFace"]
        end

        DetPool -->|Read/Write Track State| RedisTracks[("Redis Track State Cache")]
        DetPool -->|Publish| TopicTracked["Topic: tracked_faces"]
        
        TopicTracked -->|Consume| QualPool["Quality & Liveness GPU Pool"]
        QualPool -->|gRPC Batch Request| Triton
        
        %% Quality check failures route to review queue
        QualPool -->|Publish Spoof/Low Quality| TopicReview["Topic: review_events"]
        QualPool -->|Publish Verified| TopicVerified["Topic: verified_faces"]
        
        TopicVerified -->|Consume| RecPool["Recognition Ensemble GPU Pool"]
        RecPool -->|gRPC Batch Request| Triton
        RecPool -->|Publish Embeddings| TopicEmbed["Topic: embeddings"]
    end

    %% ─────────────────────────────────────────────────────────────────
    %% 5. VECTOR SEARCH & STATEFUL PROCESSING
    %% ─────────────────────────────────────────────────────────────────
    subgraph Data_Processing ["Vector Search & Evidence Fusion"]
        TopicEmbed -->|Consume| SearchWorker["Vector Search Worker"]
        SearchWorker -->|Query Index| DB[("PostgreSQL + pgvector")]
        SearchWorker -->|Publish Candidates| TopicMatches["Topic: candidate_matches"]
        
        TopicMatches -->|Consume| FusionWorker["Identity Evidence Fusion Service"]
        FusionWorker -->|Checkpoint State| S3[("Amazon S3 / GCS")]
        FusionWorker -->|Local State Store| RocksDB[("RocksDB In-Memory/Disk Cache")]
        FusionWorker -->|Publish Confirmed Identity| TopicLedger["Topic: attendance_events"]
    end

    %% ─────────────────────────────────────────────────────────────────
    %% 6. BACKEND & WEB API CONTROL PLANE
    %% ─────────────────────────────────────────────────────────────────
    subgraph Control_Plane ["Control Plane & Business Logic APIs"]
        TopicLedger -->|Consume| LedgWorker["Idempotent Ingestion Worker"]
        LedgWorker -->|INSERT ON CONFLICT| DB
        
        TopicReview -->|Consume| RevWorker["Review Queue Ingestion Worker"]
        RevWorker -->|Insert Flags| DB
        
        AdminApp["Admin / Staff Web UI"] -->|HTTPS| Kong["Kong API Gateway / WAF"]
        StudentApp["Student Portal / Mobile"] -->|HTTPS| Kong
        
        Kong -->|Auth / Route| API["FastAPI Stateless Replicas"]
        API -->|Read/Write Metadata| DB
        API -->|Cache Queries| RedisCache[("Redis Config/Cache")]
        API -->|Load Config| ConfigSvc["Live Config Service"]
        
        FusionWorker -->|Poll Config every 10s| ConfigSvc
    end

    %% ─────────────────────────────────────────────────────────────────
    %% 7. CROSS-CUTTING FABRICS
    %% ─────────────────────────────────────────────────────────────────
    subgraph Security_Fabric ["Security Fabric"]
        KMS["KMS Envelope Encryption"] -->|Encrypts| DB
        KMS -->|Encrypts| S3
        Linkerd["Linkerd Service Mesh"] -->|Enforces mTLS| Msg_Bus
        Linkerd -->|Enforces mTLS| Inference_Services
        Linkerd -->|Enforces mTLS| Control_Plane
    end

    subgraph Observability_Fabric ["Observability & Telemetry"]
        Prom["Prometheus"] -->|Scrape Metrics| Triton
        Prom -->|Scrape Metrics| DetPool
        Prom -->|Scrape Metrics| API
        Prom --> Grafana["Grafana Dashboards"]
        
        Loki["Loki Log Aggregator"] -->|Aggregate Logs| Grafana
        Tempo["Tempo Distributed Tracing"] -->|Correlate Spans| Grafana
    end

    subgraph Deployments ["GitOps Delivery"]
        Git["Git Repository"] -->|Trigger Commit| Actions["GitHub Actions CI/CD"]
        Actions -->|Push Helm Charts| Argo["ArgoCD Controller"]
        Argo -->|Reconcile State| EKS["EKS / GKE Clusters"]
    end
```
