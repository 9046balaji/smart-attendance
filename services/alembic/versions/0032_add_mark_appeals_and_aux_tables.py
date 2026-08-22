"""add mark_appeals and aux tables

Revision ID: 0032_add_mark_appeals_and_aux_tables
Revises: 0031_sync_student_dept_campus_fks
Create Date: 2026-08-22 15:40:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '0032_add_mark_appeals_and_aux_tables'
down_revision = '0031_sync_student_dept_campus_fks'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Voice embeddings table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS voice_embeddings (
            id SERIAL PRIMARY KEY,
            student_id TEXT NOT NULL REFERENCES students(id),
            embedding BYTEA NOT NULL,
            enrolled_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            audio_duration_sec FLOAT,
            snr_db FLOAT,
            UNIQUE(student_id)
        );
        """
    )

    # 2. Mark appeals table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mark_appeals (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(50) NOT NULL,
            student_name VARCHAR(150),
            subject_code VARCHAR(50) NOT NULL,
            subject_name VARCHAR(150),
            assessment_type VARCHAR(50) NOT NULL,
            original_marks NUMERIC(5,2) NOT NULL,
            max_marks NUMERIC(5,2) NOT NULL DEFAULT 30,
            appeal_reason TEXT NOT NULL,
            evidence_doc TEXT,
            fee_paid BOOLEAN DEFAULT TRUE,
            fee_amount NUMERIC(8,2) DEFAULT 200,
            status VARCHAR(50) NOT NULL DEFAULT 'pending',
            submitted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            resolved_at TIMESTAMP WITH TIME ZONE,
            revised_marks NUMERIC(5,2),
            resolver_notes TEXT,
            sla_deadline TIMESTAMP WITH TIME ZONE
        );
        """
    )

    # Seed mark_appeals demo data
    op.execute(
        """
        INSERT INTO mark_appeals (id, student_id, student_name, subject_code, subject_name, assessment_type, original_marks, max_marks, appeal_reason, fee_paid, fee_amount, status, submitted_at, sla_deadline)
        VALUES 
        (101, '21B91A0501', 'Balaji G', 'CS301', 'Database Systems', 'mid1', 24, 30, 'Discrepancy in Query Optimization question evaluation (Q4b). Answer matched standard textbook formulation.', TRUE, 200, 'pending', NOW() - INTERVAL '36 hours', NOW() + INTERVAL '36 hours'),
        (102, '21B91A0512', 'Ananya Sharma', 'CS302', 'Operating Systems', 'mid2', 21, 30, 'Scheduler algorithm deadlock question partial credit requested due to step-by-step Gantt chart calculation.', TRUE, 200, 'under_review', NOW() - INTERVAL '50 hours', NOW() + INTERVAL '22 hours'),
        (103, '21B91A0545', 'Karthik Verma', 'AI301', 'Machine Learning', 'lab', 18, 30, 'Code compilation verified by lab instructor during exam time slot.', TRUE, 200, 'resolved_revised', NOW() - INTERVAL '90 hours', NOW() - INTERVAL '18 hours')
        ON CONFLICT (id) DO NOTHING;
        """
    )

    # 3. Fee status table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fee_status (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(50) NOT NULL,
            student_name VARCHAR(150),
            department VARCHAR(50),
            year INT,
            section VARCHAR(10),
            fee_due NUMERIC(10,2) DEFAULT 0,
            fee_status VARCHAR(50) DEFAULT 'paid',
            exam_barred_due_fee BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    # 4. R grade ledger table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS r_grade_ledger (
            id SERIAL PRIMARY KEY,
            student_id VARCHAR(50) NOT NULL,
            student_name VARCHAR(150),
            department VARCHAR(50),
            year INT,
            subject_code VARCHAR(50),
            subject_name VARCHAR(150),
            semester_barred VARCHAR(50),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    # 5. Faculty workload table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS faculty_workload (
            id SERIAL PRIMARY KEY,
            faculty_id VARCHAR(50) NOT NULL,
            faculty_name VARCHAR(150),
            department VARCHAR(50),
            sessions_this_week INT DEFAULT 0,
            expected_weekly_hours INT DEFAULT 16,
            conducted_hours INT DEFAULT 0,
            variance_pct NUMERIC(5,2) DEFAULT 0.0,
            subjects TEXT[] DEFAULT '{}',
            sessions_this_month INT DEFAULT 0,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS faculty_workload CASCADE;")
    op.execute("DROP TABLE IF EXISTS r_grade_ledger CASCADE;")
    op.execute("DROP TABLE IF EXISTS fee_status CASCADE;")
    op.execute("DROP TABLE IF EXISTS mark_appeals CASCADE;")
    op.execute("DROP TABLE IF EXISTS voice_embeddings CASCADE;")
