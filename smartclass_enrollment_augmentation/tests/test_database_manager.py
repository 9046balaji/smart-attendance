import os
import sys
from unittest.mock import MagicMock, patch
import pytest

# Ensure SQLAlchemy and models can be imported or mocked
with patch("sqlalchemy.create_engine"), patch("sqlalchemy.orm.Session"):
    from hub.database_manager import DatabaseManager
    from hub.models import Student, FaceEmbedding, OrganizationNode, NodeType

@patch("hub.database_manager.create_engine")
@patch("hub.database_manager.Base.metadata.create_all")
def test_database_manager_init(mock_create_all, mock_create_engine):
    """Verify DatabaseManager connects and runs create_all on initialization."""
    db = DatabaseManager("postgresql+psycopg://fake_user:fake_pass@localhost/smartclass")
    assert mock_create_engine.called
    assert mock_create_all.called
    
    db.close()
    assert db._engine.dispose.called

@patch("hub.database_manager.create_engine")
@patch("hub.database_manager.Base.metadata.create_all")
@patch("hub.database_manager.Session")
def test_upsert_student_hierarchy(mock_session, mock_create_all, mock_create_engine):
    """Verify upsert_student_hierarchy handles org nodes queries and inserts student."""
    db = DatabaseManager("postgresql+psycopg://fake_user:fake_pass@localhost/smartclass")
    
    # Mock database session execution returning existing or new nodes
    session_instance = MagicMock()
    mock_session.return_value.__enter__.return_value = session_instance

    # Mock organization nodes query results to return None (i.e. not exists)
    session_instance.execute.return_value.scalar_one_or_none.return_value = None
    
    student_data = {
        "student_id": "STU1",
        "name": "Alice",
        "roll_number": "R1"
    }

    student = db.upsert_student_hierarchy(
        year=2026,
        branch="CSE",
        section="A",
        student_data=student_data
    )

    assert student is not None
    assert session_instance.add.called
    assert session_instance.commit.called

@patch("hub.database_manager.create_engine")
@patch("hub.database_manager.Base.metadata.create_all")
@patch("hub.database_manager.Session")
def test_add_face_embeddings(mock_session, mock_create_all, mock_create_engine):
    """Verify add_face_embeddings inserts face vectors and links to student."""
    db = DatabaseManager("postgresql+psycopg://fake_user:fake_pass@localhost/smartclass")
    
    session_instance = MagicMock()
    mock_session.return_value.__enter__.return_value = session_instance

    import numpy as np
    emb = np.random.randn(512).astype(np.float32)
    
    count = db.add_face_embeddings(
        student_id="STU1",
        embeddings=[emb],
        session_timestamp=None,
        quality_score=0.95
    )

    assert count == 1
    assert session_instance.add.called
    assert session_instance.commit.called
