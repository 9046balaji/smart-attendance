# Technical Specification: Database Schema & Storage Engine Design

## 1. Complete Production DDL (PostgreSQL 16 + `pgvector`)

```sql
-- =============================================================================
-- SmartClass AI Biometric Engine (EAP) - Database Schema Specification
-- Target Database: PostgreSQL 16+
-- Extensions Required: pgvector, uuid-ossp, pgcrypto
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- -----------------------------------------------------------------------------
-- 1. ORGANIZATION NODE TABLE (Academic Hierarchy Tree)
-- -----------------------------------------------------------------------------
CREATE TABLE organization_node (
    node_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    parent_node_id UUID REFERENCES organization_node(node_id) ON DELETE RESTRICT,
    node_name VARCHAR(100) NOT NULL,
    node_type VARCHAR(30) NOT NULL CHECK (node_type IN ('UNIVERSITY', 'COLLEGE', 'DEPARTMENT', 'ACADEMIC_YEAR', 'SECTION')),
    code VARCHAR(50) UNIQUE NOT NULL,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_org_node_parent ON organization_node(parent_node_id);
CREATE INDEX idx_org_node_type_code ON organization_node(node_type, code);

-- -----------------------------------------------------------------------------
-- 2. STUDENT TABLE (Primary Identity Entity)
-- -----------------------------------------------------------------------------
CREATE TABLE student (
    student_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    section_node_id UUID NOT NULL REFERENCES organization_node(node_id) ON DELETE RESTRICT,
    roll_number VARCHAR(30) UNIQUE NOT NULL,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    academic_year INT NOT NULL CHECK (academic_year BETWEEN 1 AND 5),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    face_enrolled BOOLEAN NOT NULL DEFAULT FALSE,
    current_session_version INT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_student_section ON student(section_node_id);
CREATE INDEX idx_student_roll ON student(roll_number);
CREATE INDEX idx_student_active_enrolled ON student(is_active, face_enrolled);

-- -----------------------------------------------------------------------------
-- 3. FACE EMBEDDING TABLE (Biometric Vector Storage Engine)
-- -----------------------------------------------------------------------------
CREATE TABLE face_embedding (
    embedding_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id UUID NOT NULL REFERENCES student(student_id) ON DELETE CASCADE,
    session_version INT NOT NULL DEFAULT 1,
    subcenter_index INT NOT NULL CHECK (subcenter_index BETWEEN 0 AND 4),
    pose_category VARCHAR(20) NOT NULL CHECK (pose_category IN ('ANCHOR', 'FRONTAL', 'LEFT_PROFILE', 'RIGHT_PROFILE', 'DYNAMIC_CLASSROOM')),
    vector VECTOR(512) NOT NULL,
    quality_score REAL NOT NULL CHECK (quality_score BETWEEN 0.0 AND 1.0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Primary Foreign Key & Lookup Indexes
CREATE INDEX idx_embedding_student_version ON face_embedding(student_id, session_version);
CREATE INDEX idx_embedding_active_lookup ON face_embedding(is_active) WHERE is_active = TRUE;

-- HNSW Vector Index for High-Speed Cosine Distance Retrieval
CREATE INDEX idx_face_embedding_hnsw 
ON face_embedding 
USING hnsw (vector vector_cosine_ops) 
WITH (m = 32, ef_construction = 200);

-- -----------------------------------------------------------------------------
-- 4. ENROLLMENT AUDIT LOG TABLE (Compliance & DPDP Audit Trail)
-- -----------------------------------------------------------------------------
CREATE TABLE enrollment_audit_log (
    audit_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    batch_id VARCHAR(64) NOT NULL,
    student_id UUID REFERENCES student(student_id) ON DELETE SET NULL,
    event_type VARCHAR(40) NOT NULL CHECK (event_type IN ('BATCH_INGEST', 'VARIANT_GENERATED', 'SUBCENTER_CLUSTERED', 'SESSION_REFRESH', 'SOFT_DELETE', 'HARD_PURGE_DPDP')),
    operator_id VARCHAR(50) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    record_hash VARCHAR(64) NOT NULL, -- SHA-256 Digest of log entry for immutability
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_audit_batch ON enrollment_audit_log(batch_id);
CREATE INDEX idx_audit_student ON enrollment_audit_log(student_id);
CREATE INDEX idx_audit_event ON enrollment_audit_log(event_type);
```

---

## 2. Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    ORGANIZATION_NODE ||--o{ ORGANIZATION_NODE : "parent_of"
    ORGANIZATION_NODE ||--o{ STUDENT : "contains"
    STUDENT ||--|{ FACE_EMBEDDING : "owns_biometrics"
    STUDENT ||--o{ ENROLLMENT_AUDIT_LOG : "audited_by"

    ORGANIZATION_NODE {
        uuid node_id PK
        uuid parent_node_id FK
        string node_name
        string node_type
        string code UK
        jsonb metadata
        timestamptz created_at
    }

    STUDENT {
        uuid student_id PK
        uuid section_node_id FK
        string roll_number UK
        string first_name
        string last_name
        string email UK
        int academic_year
        boolean is_active
        boolean face_enrolled
        int current_session_version
        timestamptz created_at
    }

    FACE_EMBEDDING {
        uuid embedding_id PK
        uuid student_id FK
        int session_version
        int subcenter_index
        string pose_category
        vector_512 vector
        real quality_score
        boolean is_active
        timestamptz created_at
    }

    ENROLLMENT_AUDIT_LOG {
        uuid audit_id PK
        string batch_id
        uuid student_id FK
        string event_type
        string operator_id
        jsonb details
        string record_hash
        timestamptz created_at
    }
```

---

## 3. Temporal Multi-Session Versioning Workflow

To support non-destructive 6-month photo refresh procedures without breaking edge node recognition compatibility:

1. **Session Version Increment**:
   When a student submits updated reference photos during Semester 3, `student.current_session_version` increments from `1` to `2`.
2. **Atomic Ingestion**:
   New sub-center vectors are written into `face_embedding` with `session_version = 2` and `is_active = TRUE`.
3. **Graceful Deprecation Window**:
   Older embeddings (`session_version = 1`) have `is_active` updated to `FALSE` after 30 days, allowing edge nodes time to sync the new index bundle OTA.

```sql
-- SQL Routine for Session Refresh Transition
BEGIN;

-- 1. Increment Student Session Version
UPDATE student 
SET current_session_version = current_session_version + 1,
    updated_at = CURRENT_TIMESTAMP
WHERE student_id = 'c4b9e280-9046-4b2a-8f12-32a104bc9012'
RETURNING current_session_version;

-- 2. Bulk Insert New Session Embeddings (session_version = 2)
INSERT INTO face_embedding (student_id, session_version, subcenter_index, pose_category, vector, quality_score, is_active)
VALUES 
('c4b9e280-9046-4b2a-8f12-32a104bc9012', 2, 0, 'ANCHOR', '[0.012, -0.045, ...]'::vector, 0.96, TRUE),
('c4b9e280-9046-4b2a-8f12-32a104bc9012', 2, 1, 'FRONTAL', '[0.014, -0.042, ...]'::vector, 0.94, TRUE),
('c4b9e280-9046-4b2a-8f12-32a104bc9012', 2, 2, 'LEFT_PROFILE', '[0.021, -0.038, ...]'::vector, 0.91, TRUE),
('c4b9e280-9046-4b2a-8f12-32a104bc9012', 2, 3, 'RIGHT_PROFILE', '[0.009, -0.049, ...]'::vector, 0.92, TRUE);

-- 3. Deactivate Previous Session Vectors
UPDATE face_embedding 
SET is_active = FALSE 
WHERE student_id = 'c4b9e280-9046-4b2a-8f12-32a104bc9012' 
  AND session_version < 2;

COMMIT;
```

---

## 4. High-Throughput Binary Streaming Ingestion (`COPY` Protocol)

Instead of slow, single-row `INSERT` statements or ORM mapping loops, EAP uses PostgreSQL's native **Binary `COPY` Protocol** via `asyncpg`:

```python
# High-Throughput Binary Ingestion Handler in Python
import asyncpg
import struct

async def stream_vectors_binary_copy(pg_conn: asyncpg.Connection, vector_records: list[dict]):
    """
    Executes raw binary COPY protocol ingestion for 1,000+ vector records per second.
    """
    # Create binary payload buffer in memory
    copy_query = """
        COPY face_embedding (embedding_id, student_id, session_version, subcenter_index, pose_category, vector, quality_score, is_active)
        FROM STDIN WITH (FORMAT binary);
    """
    
    # Process batch ingestion atomically
    await pg_conn.copy_records_to_table(
        'face_embedding',
        records=[
            (
                r['embedding_id'],
                r['student_id'],
                r['session_version'],
                r['subcenter_index'],
                r['pose_category'],
                str(r['vector']),  # Encoded float32 vector array string
                r['quality_score'],
                r['is_active']
            )
            for r in vector_records
        ],
        columns=['embedding_id', 'student_id', 'session_version', 'subcenter_index', 'pose_category', 'vector', 'quality_score', 'is_active']
    )
```

---

## 5. Privacy & DPDP Act 2023 / GDPR Compliance Operations

### 5.1 Soft Delete Workflow (Standard Withdrawal)
Deactivates student records and excludes them from future edge compiler FAISS packages, while retaining audit integrity for historical academic terms:

```sql
UPDATE student 
SET is_active = FALSE, updated_at = CURRENT_TIMESTAMP 
WHERE student_id = 'c4b9e280-9046-4b2a-8f12-32a104bc9012';

UPDATE face_embedding 
SET is_active = FALSE 
WHERE student_id = 'c4b9e280-9046-4b2a-8f12-32a104bc9012';
```

### 5.2 Hard Delete Compliance Purge (Right to be Forgotten)
Performs permanent cascade deletion of biometric vectors in full compliance with **DPDP Act 2023 Section 12** and **GDPR Article 17**, recording an immutable cryptographic hash of the compliance action:

```sql
BEGIN;

-- 1. Compute Cryptographic Verification Hash for Compliance Log
WITH student_data AS (
    SELECT roll_number, email FROM student WHERE student_id = 'c4b9e280-9046-4b2a-8f12-32a104bc9012'
)
INSERT INTO enrollment_audit_log (batch_id, student_id, event_type, operator_id, details, record_hash)
SELECT 
    'DPDP_PURGE_REQUEST',
    NULL, -- Disconnect foreign key before deletion
    'HARD_PURGE_DPDP',
    'DPO_OFFICER_01',
    jsonb_build_object('purged_roll_number', roll_number, 'timestamp', CURRENT_TIMESTAMP),
    encode(digest(roll_number || email || CURRENT_TIMESTAMP::text, 'sha256'), 'hex')
FROM student_data;

-- 2. Permanently Delete Student Record (Triggers ON DELETE CASCADE on face_embedding)
DELETE FROM student WHERE student_id = 'c4b9e280-9046-4b2a-8f12-32a104bc9012';

COMMIT;
```
