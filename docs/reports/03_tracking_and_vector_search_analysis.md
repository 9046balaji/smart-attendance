# Architectural Report 03: Tracking & Vector Search Engine Analysis

This report evaluates the core data-plane components of the SmartClass runtime: the multi-object tracking system (ByteTrack vs. BoT-SORT-ReID) and the vector similarity search architecture (Local FAISS files vs. Dedicated Vector DBs vs. pgvector).

---

## 1. Object Tracking: ByteTrack vs. BoT-SORT-ReID

Multi-object tracking (MOT) is responsible for maintaining unique ID tags for each face across sequential video frames. This input is critical for the **Identity Evidence Fusion Engine**, which aggregates recognition confidence over a continuous track lineage.

```
Classroom Occlusion Scenario:
┌───────────┐         ┌───────────┐         ┌───────────┐
│ Frame t-1 │  ───►   │  Frame t  │  ───►   │ Frame t+1 │
│ Track ID1 │         │ Occluded! │         │ Track ID2 │ (ByteTrack loses identity)
└───────────┘         └───────────┘         └───────────┘
                                                  ▲
                                                  │ (ReID descriptor matches appearance)
                                            ┌─────┴─────┐
                                            │ Track ID1 │ (BoT-SORT-ReID preserves identity)
                                            └───────────┘
```

### ByteTrack (Current & Target V0)
ByteTrack is a motion-centric tracking algorithm:
* **Mechanism:** Uses a Kalman filter to predict the next bounding box position. It runs linear assignment using Intersection-over-Union (IoU) overlap metrics. It matches high-confidence detections first, then uses low-confidence detections to preserve tracks during minor motion blurs.
* **Limitations in Classrooms:** Students are seated close together. When a student leans over, whispers, or walks down an aisle, they occlude others. Because ByteTrack has no appearance memory, any occlusion lasting longer than 1-2 seconds causes the Kalman filter covariance to expand, breaking the track. The student is assigned a new Track ID, causing the Evidence Fusion engine to start accumulation from zero, resulting in a **False Absent**.

### BoT-SORT-ReID (Target V1 - Recommended)
BoT-SORT-ReID integrates camera motion compensation, improved Kalman state vector formulations, and appearance re-identification (ReID):
* **Re-Identification Descriptor:** Extracts a small feature vector (appearance embedding) for each bounding box.
* **Consensus Association:** Combines motion similarity (Kalman prediction) with appearance similarity (cosine distance of ReID embeddings).
* **Robustness:** If a student is occluded for 5–10 seconds, their motion track is terminated. However, the moment they reappear, BoT-SORT-ReID compares their face appearance against the database of recently active tracks and re-associates them with their original Track ID.
* *Verdict:* **BoT-SORT-ReID** is critical for classrooms. In an edge environment, the cost of running a ReID extractor was prohibitive. In the cloud environment, GPUs run Triton, making the incremental cost of ReID extraction negligible.

---

## 2. Vector Indexing: Local FAISS vs. Qdrant/Milvus vs. pgvector

Face recognition requires searching a 512-dimensional query vector against enrolled students. The storage and query architecture dictates system resilience, synchronization speed, and transactional safety.

```
Vector Storage Evolution:
┌────────────────────────────────────────────────────────────────────────┐
│ 1. Current: Local FAISS Sync                                           │
│   [Hub Postgres] ──(Rebuild Index)──► [faiss_index.bin] ──(mTLS Sync)──► [Edge Local RAM]
├────────────────────────────────────────────────────────────────────────┤
│ 2. Target V0: Dual Databases                                           │
│   [FastAPI] ──┬──(Write metadata)──► [PostgreSQL]                       │
│               └──(Write vectors)───► [Qdrant/Milvus Cluster]           │ (Consistency Risk)
├────────────────────────────────────────────────────────────────────────┤
│ 3. Target V1: Unified Database (Recommended)                           │
│   [FastAPI] ────(ACID Transaction)────► [PostgreSQL + pgvector]        │ (Guaranteed Sync)
└────────────────────────────────────────────────────────────────────────┘
```

### 1. Local FAISS File Sync (Current System)
* **Mechanism:** The central hub compiles a global FAISS index, encrypts it using AES-256-GCM, and distributes it to edge nodes via Redis pub/sub. The edge node decrypts it to RAM.
* **Issues:**
  * **Synchronization Lag:** If a student is enrolled, they cannot be recognized at the edge until a new FAISS bundle is compiled, uploaded, downloaded, and hot-swapped.
  * **Memory Overhead:** Storing global FAISS arrays in edge RAM consumes valuable local resources.
  * **Security Risk:** If an edge node is physically compromised, the decrypted student map and embeddings are vulnerable in memory.

### 2. Managed Vector Database: Qdrant / Milvus (Target V0)
* **Mechanism:** A separate database cluster manages vectors.
* **Pros:** Highly scalable; optimized for billions of vectors; supports dynamic HNSW indexing.
* **Cons:**
  * **Operational Complexity:** Adding Qdrant/Milvus introduces a new database cluster to configure, secure, backup, and monitor.
  * **Split-Brain Consistency:** Relational student records are stored in PostgreSQL, while embeddings are stored in Qdrant. If the system crashes mid-transaction, Postgres may record an enrollment that Qdrant lacks, leading to orphan records.

### 3. PostgreSQL + pgvector (Target V1 - Recommended)
* **Mechanism:** The `pgvector` extension is enabled in the existing PostgreSQL instance. Vectors are stored in a `vector(512)` column in the relational database.
* **Pros:**
  * **ACID Transactions:** Embedding writes and relational updates occur in a single, atomic SQL transaction. If a write fails, the entire transaction rolls back.
  * **Zero Sync Lag:** A newly enrolled student is immediately searchable.
  * **Section-Scoped Partitions:** Section-scoping is native. The query searches only the active section's partition:
    ```sql
    SELECT student_id, (embedding <=> :query_vector) AS distance 
    FROM face_embeddings 
    WHERE section_id = :section_id AND is_active = TRUE 
    ORDER BY distance ASC LIMIT 1;
    ```
  * **Unified Security:** Relational data and vectors share the same IAM roles, encryption keys, and backup schedule.

---

## 3. Scale-Based Quantitative Analysis

To validate the `pgvector` selection, we evaluate the system sizing and query metrics:

### Core Data Volume Estimation
* **Enrolled Students ($N$):** 15,000 students.
* **Sub-Centers per Student ($K$):** 3 sub-centers (frontal, left turn, right turn).
* **Ensemble Models ($M$):** 4 models (AdaFace, ArcFace, MobileFaceNet, LVFace).
* **Total Vector Count ($V$):** 
  $$V = 15,000 \times 3 \times 4 = 180,000 \text{ vectors}$$

### Hardware Sizing for pgvector
A 512-dimensional vector of `float32` values occupies:
$$512 \times 4 \text{ bytes} = 2,048 \text{ bytes per vector}$$
The total vector dataset size on disk is:
$$180,000 \times 2,048 \text{ bytes} \approx 368.64 \text{ MB}$$

* **RAM Requirements:** The entire vector dataset (368.64 MB) easily fits in the RAM cache of a standard Postgres instance.
* **Index Sizing (HNSW):** An HNSW index for 180,000 vectors requires approximately 400 to 500 MB of additional RAM. A modest db.m6g.large (8 GB RAM) database instance can run Postgres, cache the vector table, and maintain the indexes entirely in-memory.

### Query Latency Metrics
Because the query is scoped to a single classroom section (average section size: 60 students, $60 \times 3 \times 4 = 720$ vectors):
* **Index-less Scan:** Scanning 720 vectors sequentially takes $<0.1\text{ms}$.
* **HNSW Scan:** Using an HNSW index on `embedding` with `vector_cosine_ops` yields sub-millisecond queries, matching Qdrant/Milvus latency while retaining PostgreSQL transactional safety.

---

## 4. Architectural Recommendation

We recommend implementing **Target V1 Data Plane Components**:
1. **Deploy BoT-SORT-ReID on Triton** to stabilize identity tracking in high-occlusion classroom environments.
2. **Standardize on PostgreSQL + pgvector** as the single source of truth for both relational metadata and face embeddings, avoiding the cost and consistency risks of a standalone vector database.
3. **Partition the `face_embeddings` table by `section_id`** to guarantee localized, high-performance database searches.
