-- Database initialization scripts for PostgreSQL + pgvector

-- ============================================================================
-- 01-init-db.sql — Create database and users
-- ============================================================================
-- This script is run as the postgres superuser
-- It creates the EAP Hub database and application user

-- Create application user if it doesn't exist
-- WARNING: Override password via EAP_DB_PASSWORD environment variable in production
DO $$
BEGIN
    CREATE USER eap_admin WITH PASSWORD 'eap_secure_pass_2026';
    EXCEPTION WHEN duplicate_object THEN
        RAISE NOTICE 'User eap_admin already exists';
END
$$;

-- Alter user permissions
ALTER USER eap_admin CREATEDB;
ALTER USER eap_admin CREATEROLE;

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE eap_hub TO eap_admin;

-- Log initialization
SELECT now() AS init_timestamp, 'Database initialization started' AS message;
