"""Test suite for Phase 5: FAISS Vector Index Compaction & Optimization."""
from pathlib import Path
from smartclass_common.faiss_search import FAISSIndex


def test_faiss_compaction_method_exists():
    """Verify compact_and_recluster_index method is defined on FAISSIndex."""
    idx = FAISSIndex(auto_load=False)
    assert hasattr(idx, "compact_and_recluster_index")


def test_faiss_compaction_on_empty_index():
    """Verify compaction on uninitialized/empty index returns safe status."""
    idx = FAISSIndex(auto_load=False)
    res = idx.compact_and_recluster_index()
    assert res["status"] == "empty"
    assert res["initial_vectors"] == 0


def test_faiss_compaction_endpoint_defined():
    """Verify POST /compact endpoint exists in faiss_agent_routes.py."""
    content = Path("services/app/api/routers/agents/faiss_agent_routes.py").read_text(encoding="utf-8")
    assert '@router.post("/compact"' in content
    assert "compact_faiss_index" in content
