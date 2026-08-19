-- ============================================================================
-- 03-schema.sql — Create database schema
-- ============================================================================
-- SmartClass EAP Hub schema with pgvector integration

-- Create ENUM types
CREATE TYPE student_status AS ENUM ('active', 'inactive', 'transferred', 'graduated');
CREATE TYPE embedding_status AS ENUM ('active', 'inactive', 'flagged', 'archived');
CREATE TYPE quality_status AS ENUM ('PASS', 'FLAG', 'REJECT');

-- Students table
CREATE TABLE IF NOT EXISTS students (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    roll_number VARCHAR(50) NOT NULL UNIQUE,
    branch VARCHAR(100) NOT NULL,
    year INTEGER NOT NULL,
    section VARCHAR(50) NOT NULL,
    dob DATE,
    status student_status DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    section_path VARCHAR(255) GENERATED ALWAYS AS (year::text || '/' || branch || '/' || section) STORED,
    CONSTRAINT valid_year CHECK (year >= 2000 AND year <= 2100),
    CONSTRAINT valid_branch_section CHECK (length(branch) > 0 AND length(section) > 0)
);

-- Embeddings table with vector storage
CREATE TABLE IF NOT EXISTS face_embeddings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    embedding VECTOR(512) NOT NULL,
    embedding_hash VARCHAR(64) UNIQUE NOT NULL,  -- SHA-256 for dedup
    session_version INTEGER DEFAULT 1,
    quality_score NUMERIC(5, 4) CHECK (quality_score >= 0 AND quality_score <= 1),
    quality_status quality_status DEFAULT 'PASS',
    source_image_hash VARCHAR(64),
    variants_accepted INTEGER DEFAULT 0,
    variants_rejected INTEGER DEFAULT 0,
    status embedding_status DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT valid_session CHECK (session_version >= 1)
);

-- Enrollment events table (audit trail)
CREATE TABLE IF NOT EXISTS enrollment_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    student_id_hash VARCHAR(64) NOT NULL,  -- SHA-256 hash (DPDP compliant)
    event_type VARCHAR(50) NOT NULL,
    event_data JSONB,  -- Flexible event metadata
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    batch_id VARCHAR(100),
    CONSTRAINT valid_event_type CHECK (event_type IN (
        'enrollment_start', 'enrollment_complete', 'enrollment_failed',
        'student_moved', 'student_deactivated', 'student_reactivated',
        'batch_summary', 'low_variant_alert'
    ))
);

-- Batch metadata table
CREATE TABLE IF NOT EXISTS batch_metadata (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    batch_id VARCHAR(100) NOT NULL UNIQUE,
    csv_source VARCHAR(255),
    total_students INTEGER,
    successfully_enrolled INTEGER,
    failed_enrollments INTEGER,
    total_variants_accepted INTEGER,
    total_variants_rejected INTEGER,
    duration_seconds NUMERIC(10, 2),
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    status VARCHAR(20) DEFAULT 'in_progress',  -- in_progress, completed, failed
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Section hierarchy table (for edge compilation)
CREATE TABLE IF NOT EXISTS section_hierarchy (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    year INTEGER NOT NULL,
    branch VARCHAR(100) NOT NULL,
    section VARCHAR(50) NOT NULL,
    description VARCHAR(255),
    capacity INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(year, branch, section)
);

-- Create indexes for performance
CREATE INDEX idx_students_student_id ON students(student_id);
CREATE INDEX idx_students_status ON students(status);
CREATE INDEX idx_students_section_path ON students(section_path);
CREATE INDEX idx_students_year_branch_section ON students(year, branch, section);

CREATE INDEX idx_embeddings_student_id ON face_embeddings(student_id);
CREATE INDEX idx_embeddings_status ON face_embeddings(status);
CREATE INDEX idx_embeddings_session ON face_embeddings(session_version);
CREATE INDEX idx_embeddings_hash ON face_embeddings(embedding_hash);
CREATE INDEX idx_embeddings_created ON face_embeddings(created_at);

-- Vector similarity index (for pgvector)
CREATE INDEX idx_embeddings_vector ON face_embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

CREATE INDEX idx_enrollment_events_student_hash ON enrollment_events(student_id_hash);
CREATE INDEX idx_enrollment_events_type ON enrollment_events(event_type);
CREATE INDEX idx_enrollment_events_batch ON enrollment_events(batch_id);
CREATE INDEX idx_enrollment_events_created ON enrollment_events(created_at);

CREATE INDEX idx_batch_metadata_status ON batch_metadata(status);
CREATE INDEX idx_batch_metadata_created ON batch_metadata(created_at);

-- Create triggers for updated_at timestamps
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER students_updated_at_trigger
BEFORE UPDATE ON students
FOR EACH ROW
EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER embeddings_updated_at_trigger
BEFORE UPDATE ON face_embeddings
FOR EACH ROW
EXECUTE FUNCTION update_updated_at_column();

-- Grant permissions to application user
GRANT CONNECT ON DATABASE eap_hub TO eap_admin;
GRANT USAGE ON SCHEMA public TO eap_admin;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO eap_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO eap_admin;
GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public TO eap_admin;

-- Log completion
SELECT now() AS schema_init_timestamp, 'Schema initialization completed' AS message;
