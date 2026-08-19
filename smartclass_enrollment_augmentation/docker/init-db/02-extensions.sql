-- ============================================================================
-- 02-extensions.sql — Create PostgreSQL extensions
-- ============================================================================
-- Extensions required for EAP Hub

-- pgvector: Vector similarity search
CREATE EXTENSION IF NOT EXISTS vector;

-- uuid generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- JSON support (already built-in, just documented)
-- JSONL audit logs use native JSON support

-- For security and encryption (if needed)
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- For full-text search on student names
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Confirm extensions are loaded
SELECT extname, extversion FROM pg_extension 
WHERE extname IN ('vector', 'uuid-ossp', 'pgcrypto', 'pg_trgm') 
ORDER BY extname;
