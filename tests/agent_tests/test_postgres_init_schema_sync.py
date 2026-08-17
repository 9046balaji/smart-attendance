"""
Unit Tests for Bootstrap PostgreSQL Schema Synchronization & Common Utilities:
- Verify PostgreSQL init.sql contains LangGraph & AI Agent tables
- Verify smartclass_common.faiss_search compute_sha256 method
"""

import pytest
import os
from pathlib import Path
from smartclass_common.faiss_search import FAISSIndex


def test_init_sql_contains_v21_tables():
    init_sql_path = Path("services/postgres/init.sql")
    assert init_sql_path.exists(), "services/postgres/init.sql must exist"
    
    content = init_sql_path.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS checkpoints" in content
    assert "CREATE TABLE IF NOT EXISTS checkpoint_writes" in content
    assert "CREATE TABLE IF NOT EXISTS agent_audit_log" in content
    assert "CREATE TABLE IF NOT EXISTS od_documents" in content
    assert "CREATE TABLE IF NOT EXISTS condonation_outcomes" in content
    assert "CREATE TABLE IF NOT EXISTS voice_embeddings" in content
    assert "proxy_flag" in content


def test_faiss_search_compute_sha256(tmp_path):
    dummy_index = tmp_path / "test.bin"
    dummy_index.write_bytes(b"DUMMY_FAISS_INDEX_DATA")
    
    helper = FAISSIndex(
        index_path=str(dummy_index),
        map_path=str(tmp_path / "map.json"),
        auto_load=False
    )
    
    sha256 = helper.compute_sha256()
    assert len(sha256) == 64
    
    # Test non-existent file
    helper_empty = FAISSIndex(
        index_path=str(tmp_path / "missing.bin"),
        auto_load=False
    )
    assert helper_empty.compute_sha256() == ""
