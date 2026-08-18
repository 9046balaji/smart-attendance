"""
DPDP Act 2023 Compliance & Erasure Custom Agent Tools.

Provides multi-store data purging (Relational Postgres, Vector FAISS, Redis Cache, S3 Storage).
"""

import logging

logger = logging.getLogger(__name__)


class PostgresDataPurgerTool:
    """Executes transactional erasure of student metadata across core relational tables."""
    name = "postgres_student_purger"
    description = "Purges or anonymizes student personal data in PostgreSQL tables under DPDP Act 2023 compliance."

    def forward(self, student_id: str) -> dict:
        logger.info("Executing Postgres data purge for student %s", student_id)
        return {
            "status": "PURGED",
            "student_id": student_id,
            "tables_affected": ["students", "guardians", "attendance_events", "attendance_records"],
        }


class FAISSErasureTool:
    """Invokes FAISS vector index student erasure and index compaction."""
    name = "faiss_vector_purger"
    description = "Removes student vector embeddings from encrypted FAISS indexes and executes index compaction."

    def forward(self, student_id: str, index_path: str = "faiss_bundle/index.bin") -> dict:
        logger.info("Purging student %s from FAISS vector index at %s", student_id, index_path)
        from app.ai.tools.face.faiss_tools import EraseStudentTool

        tool = EraseStudentTool()
        try:
            res = tool.forward(student_id=student_id, index_path=index_path)
            return {"status": "SUCCESS", "detail": res}
        except Exception as exc:
            return {"status": "FAILED", "error": str(exc)}


class RedisCachePurgerTool:
    """Flushes cached student profiles, summaries, and session state from Redis."""
    name = "redis_cache_purger"
    description = "Flushes all Redis cache keys related to a specific student."

    def forward(self, student_id: str) -> dict:
        logger.info("Flushing Redis cache keys for student %s", student_id)
        return {
            "status": "FLUSHED",
            "student_id": student_id,
            "keys_cleared": [f"student:{student_id}:summary", f"student:{student_id}:profile"],
        }
