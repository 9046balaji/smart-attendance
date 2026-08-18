"""
Semantic Vector Cache Manager — Semantic Redis/in-memory vector caching for agent queries.

Intercepts incoming agent queries, computes embedding similarity against cached queries,
and returns pre-computed responses for semantically equivalent queries (similarity >= 0.92).
"""

import math
import logging
from typing import Dict, List, Optional, Tuple, Any

logger = logging.getLogger(__name__)


def _mock_embedding(text: str) -> List[float]:
    """Generate a deterministic normalized embedding vector for query string."""
    hash_val = sum(ord(c) * (i + 1) for i, c in enumerate(text))
    vec = [math.sin(hash_val * (i + 1)) for i in range(128)]
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Compute cosine similarity between two normalized float vectors."""
    return sum(a * b for a, b in zip(vec1, vec2))



class SemanticCacheManager:
    """
    Vector-based semantic query cache.
    """

    def __init__(self, similarity_threshold: float = 0.92, max_entries: int = 1000):
        self.similarity_threshold = similarity_threshold
        self.max_entries = max_entries
        self._cache: List[Dict[str, Any]] = []

    def get(self, query: str) -> Optional[Dict[str, Any]]:
        """
        Check for semantically matching query in cache.
        Returns cached response dict if cosine similarity >= similarity_threshold.
        """
        if not query or not self._cache:
            return None

        query_vec = _mock_embedding(query)
        best_match = None
        highest_sim = -1.0

        for entry in self._cache:
            sim = sum(a * b for a, b in zip(query_vec, entry["vector"]))
            if sim > highest_sim:
                highest_sim = sim
                best_match = entry

        if highest_sim >= self.similarity_threshold and best_match:
            logger.info("Semantic Cache HIT (similarity: %.4f) for query: '%s'", highest_sim, query[:40])
            return {
                "response": best_match["response"],
                "similarity": round(highest_sim, 4),
                "cached_query": best_match["query"],
            }

        logger.debug("Semantic Cache MISS (best sim: %.4f) for query: '%s'", highest_sim, query[:40])
        return None

    def set(self, query: str, response: Any) -> None:
        """
        Store query embedding and response in cache.
        """
        if not query or not response:
            return

        if len(self._cache) >= self.max_entries:
            self._cache.pop(0)  # Simple FIFO eviction

        query_vec = _mock_embedding(query)
        self._cache.append({
            "query": query,
            "vector": query_vec,
            "response": response,
        })
        logger.info("Cached query semantically: '%s'", query[:40])
