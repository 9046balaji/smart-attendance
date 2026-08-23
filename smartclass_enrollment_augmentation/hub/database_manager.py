"""
SmartClass EAP — Hub Database Manager

Provides thread-safe CRUD operations for the PostgreSQL + pgvector Hub database.

USAGE:
    from hub.database_manager import DatabaseManager

    # Either set DATABASE_URL env var or pass it directly
    db = DatabaseManager("postgresql+psycopg://user:pass@localhost/smartclass")

    # Enroll a student hierarchy
    student = db.upsert_student_hierarchy(
        year=2026, branch="CSE", section="A",
        student_data={"student_id": "CS2026001", "name": "Arun Kumar", ...}
    )

    # Store all accepted variant embeddings
    count = db.add_face_embeddings(
        student_id="CS2026001",
        embeddings=[emb1, emb2, ...],   # list of (512,) float32 arrays
        session_timestamp=datetime.now(timezone.utc),
        quality_score=0.98,
    )

TEMPORAL VERSIONING:
    When a student's appearance changes (e.g. 6-month face update), call
    add_face_embeddings() with session_version=2. The old session=1 embeddings
    remain is_active=True. Both sessions will appear in the next compiled
    FAISS edge bundle, covering both old and new appearance.

    Use deactivate_old_session() only if you want to REMOVE an old session
    (e.g. data-quality issue with the original enrollment photo).

DEPENDENCIES (install separately):
    pip install sqlalchemy==2.0.* pgvector psycopg[binary]
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from threading import Lock

import numpy as np

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# OPTIONAL IMPORTS — graceful if not installed
# ──────────────────────────────────────────────────────────────────────────────

try:
    from sqlalchemy import and_, create_engine, or_, select, text, update
    from sqlalchemy.orm import Session

    _SQLALCHEMY_OK = True
except ImportError:
    _SQLALCHEMY_OK = False
    logger.warning("SQLAlchemy not installed — DatabaseManager is disabled")

try:
    from .models import Base, FaceEmbedding, NodeType, OrganizationNode, Student

    _MODELS_OK = True
except ImportError:
    _MODELS_OK = False


# ──────────────────────────────────────────────────────────────────────────────
# DATABASE MANAGER
# ──────────────────────────────────────────────────────────────────────────────


class DatabaseManager:
    """Thread-safe CRUD manager for the SmartClass Hub PostgreSQL database.

    All Session objects are created and closed within each method call, so
    this class is safe to use from multiple threads (one session per thread,
    never shared across calls).

    Args:
        database_url: SQLAlchemy connection URL. If None, reads DATABASE_URL
                      environment variable. Must use psycopg (v3) driver, e.g.
                      "postgresql+psycopg://user:pass@localhost/smartclass"
    """

    def __init__(self, database_url: str | None = None) -> None:
        if not _SQLALCHEMY_OK or not _MODELS_OK:
            raise ImportError(
                "DatabaseManager requires: sqlalchemy pgvector psycopg[binary] — "
                "install them with: pip install sqlalchemy pgvector 'psycopg[binary]'"
            )

        url = database_url or os.environ.get("DATABASE_URL")
        if not url:
            raise ValueError(
                "No database URL provided. Either pass database_url= or "
                "set the DATABASE_URL environment variable."
            )

        self._engine = create_engine(
            url,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,  # Detect stale connections
        )
        self._lock = Lock()

        # Create all tables if they don't exist (idempotent)
        Base.metadata.create_all(self._engine)
        # create_all() adds missing *tables* but never missing *columns*, so a
        # hub database created before the P2-1 pool columns existed would keep
        # an outdated face_embedding table and every pool query would fail.
        self._ensure_pool_columns()
        # SEC-03 fix (audit §5): Only log host and database name, never credentials.
        # The first 40 chars of a postgresql+psycopg2://user:pass@host/db URL can
        # include the username and partial password, which must not appear in logs.
        try:
            from urllib.parse import urlparse as _urlparse
            _p = _urlparse(url)
            _safe_url = f"{_p.hostname}/{_p.path.lstrip('/')}"
        except Exception:
            _safe_url = "<url parse error>"
        logger.info("Hub database ready: %s", _safe_url)


    def _ensure_pool_columns(self) -> None:
        """Backfill the LRU sub-center pool columns on face_embedding.

        Uses ADD COLUMN IF NOT EXISTS so it is safe on every startup and on a
        database that already has them. Failures are logged rather than raised:
        a hub without pool columns is still fully usable for enrollment and edge
        compilation, which are the critical paths.
        """
        statements = (
            "ALTER TABLE face_embedding ADD COLUMN IF NOT EXISTS "
            "slot_type VARCHAR(16) NOT NULL DEFAULT 'dynamic'",
            "ALTER TABLE face_embedding ADD COLUMN IF NOT EXISTS slot_index INTEGER",
            "ALTER TABLE face_embedding ADD COLUMN IF NOT EXISTS "
            "match_count INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE face_embedding ADD COLUMN IF NOT EXISTS last_matched_at TIMESTAMPTZ",
            # create_all() does not add indexes to an existing table either.
            "CREATE INDEX IF NOT EXISTS ix_fe_pool_slot "
            "ON face_embedding (student_id, slot_type, is_active)",
            "ALTER TABLE face_embedding ADD COLUMN IF NOT EXISTS "
            "deactivation_reason VARCHAR(32)",
        )
        try:
            with self._engine.begin() as conn:
                for stmt in statements:
                    conn.execute(text(stmt))
        except Exception as e:
            logger.warning("Could not ensure pool columns on face_embedding: %s", e)

    # ──────────────────────────────────────────────────────────────────────────
    # LRU SUB-CENTER POOL (P2-1)
    # ──────────────────────────────────────────────────────────────────────────

    def get_active_embeddings_for_student(self, student_id: str) -> list[dict]:
        """Return the student's active pool slots for LRUSubCenterPool.

        Each dict carries the slot metadata the eviction policy needs.
        """
        with self._lock:
            with Session(self._engine) as session:
                stmt = (
                    select(FaceEmbedding)
                    .where(
                        and_(
                            FaceEmbedding.student_id == student_id,
                            FaceEmbedding.is_active == True,  # noqa: E712
                        )
                    )
                    .order_by(FaceEmbedding.slot_index, FaceEmbedding.id)
                )
                rows = session.execute(stmt).scalars().all()

                return [
                    {
                        "id": row.id,
                        "vector": np.array(row.vector, dtype=np.float32),
                        "slot_type": row.slot_type or "dynamic",
                        "slot_index": row.slot_index,
                        "match_count": int(row.match_count or 0),
                        "last_matched_at": (
                            row.last_matched_at.isoformat() if row.last_matched_at else None
                        ),
                        "session_version": int(row.session_version or 1),
                    }
                    for row in rows
                ]

    def insert_pool_embedding(
        self,
        student_id: str,
        vector,
        slot_type: str = "dynamic",
        slot_index: int | None = None,
        session_version: int = 1,
        model_version: str = "",
    ) -> None:
        """Insert one pool-slot embedding row for a student."""
        arr = np.asarray(vector, dtype=np.float32)
        if arr.shape != (512,):
            raise ValueError(f"Pool embedding must be (512,), got {arr.shape}")

        with self._lock:
            with Session(self._engine) as session:
                session.add(
                    FaceEmbedding(
                        student_id=student_id,
                        vector=arr.tolist(),
                        session_timestamp=datetime.now(timezone.utc),
                        model_version=model_version,
                        session_version=session_version,
                        slot_type=slot_type,
                        slot_index=slot_index,
                        is_active=True,
                    )
                )
                session.commit()

    def deactivate_pool_slot(self, student_id: str, slot_index: int) -> int:
        """Deactivate the dynamic slot at slot_index for a student.

        Slot 0 is the locked anchor. Losing it would destroy the student's
        identity guarantee, so it is unreachable through the eviction path even
        if a caller passes slot_index=0.
        """
        if slot_index == 0:
            logger.error(
                "Refusing to deactivate anchor slot 0 for %s — anchors are locked",
                student_id,
            )
            return 0

        with self._lock:
            with Session(self._engine) as session:
                stmt = (
                    update(FaceEmbedding)
                    .where(
                        and_(
                            FaceEmbedding.student_id == student_id,
                            FaceEmbedding.slot_index == slot_index,
                            FaceEmbedding.slot_type != "anchor",
                            FaceEmbedding.is_active == True,  # noqa: E712
                        )
                    )
                    .values(is_active=False, deactivation_reason="slot_evicted")
                )
                result = session.execute(stmt)
                session.commit()
                return int(result.rowcount or 0)

    def record_slot_match(self, student_id: str, slot_index: int) -> int:
        """Increment match_count and stamp last_matched_at for a pool slot.

        The LRU eviction policy ranks slots by recent match activity. Unless
        this is called on every successful classroom recognition, every slot
        stays at zero and eviction degrades to picking an arbitrary row.
        """
        with self._lock:
            with Session(self._engine) as session:
                stmt = (
                    update(FaceEmbedding)
                    .where(
                        and_(
                            FaceEmbedding.student_id == student_id,
                            FaceEmbedding.slot_index == slot_index,
                            FaceEmbedding.is_active == True,  # noqa: E712
                        )
                    )
                    .values(
                        match_count=FaceEmbedding.match_count + 1,
                        last_matched_at=datetime.now(timezone.utc),
                    )
                )
                result = session.execute(stmt)
                session.commit()
                return int(result.rowcount or 0)

    def close(self) -> None:
        """Dispose SQLAlchemy engine and release pooled connections."""
        self._engine.dispose()
        logger.info("Hub database connection pool closed")

    # ──────────────────────────────────────────────────────────────────────────
    # HIERARCHY + STUDENT UPSERT
    # ──────────────────────────────────────────────────────────────────────────

    def upsert_student_hierarchy(
        self,
        year: int,
        branch: str,
        section: str,
        student_data: dict,
    ) -> Student:
        """Ensure the section hierarchy exists and upsert the student record.

        Creates OrganizationNode rows for the section path if they don't
        already exist (get-or-create — safe to call repeatedly).
        Then creates or updates the Student record.

        Args:
            year:         Academic year (e.g. 2026).
            branch:       Branch code (e.g. "CSE" or "AIML").
            section:      Section letter (e.g. "A").
            student_data: Dict with keys: student_id (required), name,
                          roll_number, dob (all optional except student_id).

        Returns:
            The upserted Student ORM object (detached — do not use lazily).

        Raises:
            KeyError: If student_data does not contain 'student_id'.
        """
        student_id = student_data["student_id"]

        with self._lock:
            with Session(self._engine) as session:
                section_node = self._get_or_create_section(session, year, branch, section)

                # Upsert student
                stmt = select(Student).where(Student.student_id == student_id)
                student = session.execute(stmt).scalar_one_or_none()

                if student is None:
                    student = Student(
                        student_id=student_id,
                        name=student_data.get("name", ""),
                        roll_number=student_data.get("roll_number", ""),
                        dob=student_data.get("dob"),
                        section_id=section_node.id,
                    )
                    session.add(student)
                    logger.debug("Created student: %s", student_id)
                else:
                    # Update mutable fields on re-enroll
                    student.section_id = section_node.id
                    if "name" in student_data:
                        student.name = student_data["name"]
                    if "roll_number" in student_data:
                        student.roll_number = student_data["roll_number"]
                    if "dob" in student_data:
                        student.dob = student_data["dob"]
                    logger.debug("Updated student: %s", student_id)

                session.commit()
                session.refresh(student)

                # Detach from session before returning so caller can use it freely
                session.expunge(student)
                return student

    def enroll_student(
        self,
        student_id: str,
        name: str,
        roll_number: str,
        metadata: dict,
        embedding: object,
        session_version: int = 1,
    ) -> None:
        """Helper to enroll a student by upserting hierarchy and adding centroid embedding."""
        year = int(metadata.get("year", datetime.now().year))
        branch = metadata.get("branch", "UNKNOWN")
        section = metadata.get("section", "A")
        dob = metadata.get("dob")

        student_data = {
            "student_id": student_id,
            "name": name,
            "roll_number": roll_number,
            "dob": dob
        }

        # 1) Upsert the student and node hierarchy
        self.upsert_student_hierarchy(year, branch, section, student_data)

        # 2) Save face embeddings in the database
        embs = embedding if isinstance(embedding, list) else [embedding]
        self.add_face_embeddings(
            student_id=student_id,
            embeddings=embs,
            quality_score=1.0,
            variant_count=len(embs),
            model_version="adaface_ir_18",
            session_version=session_version
        )

    # ──────────────────────────────────────────────────────────────────────────
    # FACE EMBEDDINGS
    # ──────────────────────────────────────────────────────────────────────────

    def add_face_embeddings(
        self,
        student_id: str,
        embeddings: list,  # list[np.ndarray] — each (512,) float32
        session_timestamp: datetime | None = None,
        quality_score: float = 0.0,
        variant_count: int = 0,
        source_img_hash: str = "",
        model_version: str = "",
        session_version: int = 1,
        supersede_existing: bool = True,
    ) -> int:
        """Insert face embedding rows for a student in a single transaction.

        One database row is created per embedding vector. This preserves ALL
        individual variant embeddings (unlike EmbeddingAggregator which centroid-
        merges them). The EdgeCompiler reads these rows to build the FAISS index.

        TEMPORAL NOTE: session_version differentiates enrollment sessions.
        - session_version=1: initial enrollment
        - session_version=2: 6-month face update (old v1 rows stay active)
        Old sessions are never automatically deactivated here. Use
        deactivate_old_session() explicitly if needed.

        Args:
            student_id:        Institution student ID (must exist in Student table).
            embeddings:        List of (512,) float32 L2-normalised numpy arrays.
            session_timestamp: When the source photo was taken (default: now).
            quality_score:     Mean cosine quality score for this session.
            variant_count:     Total augmented variants tried (accepted + rejected).
            source_img_hash:   SHA-256 hex of the source image (for dedup).
            model_version:     ONNX model filename that produced these embeddings.
            session_version:   Temporal session number (1=initial, 2=6mo, ...).
            supersede_existing: When True (default), rows already stored for
                               this student *at the same session_version* are
                               deactivated first, so re-running enrollment
                               replaces that session instead of appending a
                               duplicate set. Other session versions are never
                               touched, preserving temporal versioning. Set
                               False only to deliberately accumulate within one
                               session.

        Returns:
            Number of embedding rows inserted.
        """
        if not embeddings:
            logger.warning("add_face_embeddings called with empty list for %s", student_id)
            return 0

        ts = session_timestamp or datetime.now(timezone.utc)
        count = 0

        with self._lock:
            with Session(self._engine) as session:
                if supersede_existing:
                    # Without this, every re-run of enrollment appends another
                    # full set of variant rows for the same session. A hub that
                    # had been re-enrolled eight times held ~351 rows per
                    # student instead of ~45, and aggregation_mode="all" would
                    # have carried that 8x bloat straight into the edge index.
                    superseded = session.execute(
                        update(FaceEmbedding)
                        .where(
                            and_(
                                FaceEmbedding.student_id == student_id,
                                FaceEmbedding.session_version == session_version,
                                FaceEmbedding.is_active == True,  # noqa: E712
                            )
                        )
                        .values(is_active=False, deactivation_reason="superseded")
                    ).rowcount
                    if superseded:
                        logger.debug(
                            "Superseded %d existing embeddings for %s (session_v%d)",
                            superseded,
                            student_id,
                            session_version,
                        )

                for emb in embeddings:
                    arr = np.asarray(emb, dtype=np.float32)
                    if arr.shape != (512,):
                        logger.warning(
                            "Skipping embedding with wrong shape %s for student %s",
                            arr.shape,
                            student_id,
                        )
                        continue

                    # pgvector accepts a Python list of floats
                    vec_list = arr.tolist()

                    entry = FaceEmbedding(
                        student_id=student_id,
                        vector=vec_list,
                        session_timestamp=ts,
                        quality_score=quality_score,
                        variant_count=variant_count,
                        source_img_hash=source_img_hash or None,
                        model_version=model_version,
                        session_version=session_version,
                        is_active=True,
                        deactivation_reason=None,
                    )
                    session.add(entry)
                    count += 1

                session.commit()
                logger.info(
                    "Stored %d embeddings for %s (session_v%d)",
                    count,
                    student_id,
                    session_version,
                )
        return count

    def add_face_embeddings_bulk(self, records: list[dict]) -> int:
        """High-throughput bulk insertion using fast SQLAlchemy bulk_insert_mappings.

        Args:
            records: List of dictionaries matching FaceEmbedding column fields.

        Returns:
            Number of rows inserted.
        """
        if not records:
            return 0
        with self._lock:
            with Session(self._engine) as session:
                session.bulk_insert_mappings(FaceEmbedding, records)
                session.commit()
        logger.info("Bulk ingested %d face_embedding vector rows", len(records))
        return len(records)

    # ──────────────────────────────────────────────────────────────────────────
    # QUERIES
    # ──────────────────────────────────────────────────────────────────────────

    def get_active_embeddings_for_section(
        self, section_path: str
    ) -> list[tuple[Student, list[np.ndarray]]]:
        """Return all active students and their embedding vectors for a section.

        Used by EdgeCompiler to build FAISS bundles.

        Args:
            section_path: Hierarchy path string, e.g. "2026/CSE/A".

        Returns:
            List of (Student, [embedding_arrays]) tuples. The Student object
            is detached from the session (safe to use after return).

        Raises:
            ValueError: If the section path is not found in the database.
        """
        with self._lock:
            with Session(self._engine) as session:
                node_stmt = select(OrganizationNode).where(
                    OrganizationNode.full_path == section_path
                )
                node = session.execute(node_stmt).scalar_one_or_none()
                if node is None:
                    raise ValueError(
                        f"Section not found in database: '{section_path}'. "
                        f"Run enrollment first with --target {section_path}"
                    )

                # Get all active students in this section
                student_stmt = select(Student).where(
                    and_(
                        Student.section_id == node.id,
                        Student.is_active == True,  # noqa: E712
                    )
                )
                students = session.execute(student_stmt).scalars().all()

                result: list[tuple[Student, list[np.ndarray]]] = []
                for student in students:
                    emb_stmt = select(FaceEmbedding).where(
                        and_(
                            FaceEmbedding.student_id == student.student_id,
                            FaceEmbedding.is_active == True,  # noqa: E712
                        )
                    )
                    emb_rows = session.execute(emb_stmt).scalars().all()
                    emb_arrays = [np.array(row.vector, dtype=np.float32) for row in emb_rows]

                    # Detach from session
                    session.expunge(student)
                    result.append((student, emb_arrays))

                return result

    def get_student(self, student_id: str) -> Student | None:
        """Look up a student by institution ID.

        Returns the Student ORM object (detached) or None if not found.
        Useful for incremental enrollment checks (skip already-enrolled students).
        """
        with self._lock:
            with Session(self._engine) as session:
                stmt = select(Student).where(Student.student_id == student_id)
                student = session.execute(stmt).scalar_one_or_none()
                if student is not None:
                    session.expunge(student)
                return student

    def get_students_in_subtree(self, section_path: str) -> list[Student]:
        """Return all active students under a hierarchy path (prefix match).

        Supports partial paths:
                    - "2026/CSE/A"  → one section
                    - "2026/CSE"    → all sections in branch
          - "2026"            → all students in year cohort
          - "ALL"             → entire university

        Args:
            section_path: Hierarchy path prefix or "ALL".

        Returns:
            List of detached Student objects.
        """
        with self._lock:
            with Session(self._engine) as session:
                if section_path.upper() == "ALL":
                    # All active students
                    node_ids_stmt = select(OrganizationNode.id)
                else:
                    section_path = section_path.strip().strip("/")
                    # All nodes whose full_path starts with the given prefix
                    node_ids_stmt = select(OrganizationNode.id).where(
                        or_(
                            OrganizationNode.full_path == section_path,
                            OrganizationNode.full_path.like(f"{section_path}/%"),
                        )
                    )

                node_ids = [row[0] for row in session.execute(node_ids_stmt).all()]

                if not node_ids:
                    return []

                student_stmt = select(Student).where(
                    and_(
                        Student.section_id.in_(node_ids),
                        Student.is_active == True,  # noqa: E712
                    )
                )
                students = session.execute(student_stmt).scalars().all()

                result = []
                for s in students:
                    session.expunge(s)
                    result.append(s)
                return result

    def get_active_embedding_rows_for_target(
        self,
        section_path: str,
    ) -> dict[str, list[dict]]:
        """Return active embedding rows for all active students under a target path.

        This is a scale-focused helper for edge compilation that avoids N+1
        student-by-student queries by using one joined query.

        Returns:
            Dict keyed by student_id; each value is a list of dictionaries with:
            - vector: np.ndarray of shape (512,)
            - session_version: int
            - timestamp: ISO string
        """
        with self._lock:
            with Session(self._engine) as session:
                if section_path.upper() == "ALL":
                    node_ids_stmt = select(OrganizationNode.id)
                else:
                    section_path = section_path.strip().strip("/")
                    node_ids_stmt = select(OrganizationNode.id).where(
                        or_(
                            OrganizationNode.full_path == section_path,
                            OrganizationNode.full_path.like(f"{section_path}/%"),
                        )
                    )

                node_ids = [row[0] for row in session.execute(node_ids_stmt).all()]
                if not node_ids:
                    return {}

                stmt = (
                    select(FaceEmbedding)
                    .join(Student, Student.student_id == FaceEmbedding.student_id)
                    .where(
                        and_(
                            Student.section_id.in_(node_ids),
                            Student.is_active == True,  # noqa: E712
                            FaceEmbedding.is_active == True,  # noqa: E712
                        )
                    )
                    # FaceEmbedding.id is the final tiebreaker so the row order
                    # is total and reproducible. Callers (drift_healer) map
                    # positional cluster indices back onto these rows, which is
                    # only sound if the ordering is deterministic.
                    .order_by(
                        FaceEmbedding.student_id,
                        FaceEmbedding.session_version,
                        FaceEmbedding.id,
                    )
                )
                rows = session.execute(stmt).scalars().all()

                result: dict[str, list[dict]] = {}
                for row in rows:
                    sid = row.student_id
                    if sid not in result:
                        result[sid] = []

                    timestamp = ""
                    if row.session_timestamp is not None:
                        timestamp = row.session_timestamp.isoformat()

                    result[sid].append(
                        {
                            # Primary key travels with the vector so consumers
                            # deactivate exactly the row they analysed. Left as
                            # the native type (UUID on Postgres) — never coerced.
                            "id": row.id,
                            "vector": np.array(row.vector, dtype=np.float32),
                            "session_version": int(row.session_version or 1),
                            "timestamp": timestamp,
                        }
                    )
                return result

    def deactivate_embeddings_by_id(self, embedding_ids: list) -> int:
        """Deactivate specific face_embedding rows by primary key.

        Row-precise alternative to positional deactivation. Ids are whatever
        FaceEmbedding.id holds — UUID under Postgres — and are passed through
        untouched. Returns the number of rows flipped to is_active=False.
        """
        if not embedding_ids:
            return 0

        with self._lock:
            with Session(self._engine) as session:
                stmt = (
                    update(FaceEmbedding)
                    .where(
                        and_(
                            FaceEmbedding.id.in_(embedding_ids),
                            FaceEmbedding.is_active == True,  # noqa: E712
                        )
                    )
                    .values(is_active=False, deactivation_reason="drift_healed")
                )
                result = session.execute(stmt)
                session.commit()
                return int(result.rowcount or 0)

    def get_student_section_path(self, student_id: str) -> str | None:
        """Return the current section full_path for a student, if any."""
        with self._lock:
            with Session(self._engine) as session:
                stmt = select(Student).where(Student.student_id == student_id)
                student = session.execute(stmt).scalar_one_or_none()
                if student is None or student.section_id is None:
                    return None

                node_stmt = select(OrganizationNode).where(
                    OrganizationNode.id == student.section_id
                )
                node = session.execute(node_stmt).scalar_one_or_none()
                return node.full_path if node is not None else None

    def move_student_to_section(
        self,
        student_id: str,
        target_path: str,
    ) -> tuple[str | None, str]:
        """Move an existing student to another section path.

        Args:
            student_id: Institution student ID.
            target_path: Section path in form YEAR/BRANCH/SECTION.

        Returns:
            Tuple of (old_section_path, new_section_path).
        """
        year, branch, section = self._parse_section_path(target_path)

        with self._lock:
            with Session(self._engine) as session:
                stmt = select(Student).where(Student.student_id == student_id)
                student = session.execute(stmt).scalar_one_or_none()
                if student is None:
                    raise ValueError(f"Student not found: {student_id}")

                old_path = None
                if student.section_id is not None:
                    old_node_stmt = select(OrganizationNode).where(
                        OrganizationNode.id == student.section_id
                    )
                    old_node = session.execute(old_node_stmt).scalar_one_or_none()
                    old_path = old_node.full_path if old_node is not None else None

                section_node = self._get_or_create_section(session, year, branch, section)
                student.section_id = section_node.id
                student.is_active = True
                session.commit()
                return old_path, section_node.full_path

    def deactivate_student(
        self,
        student_id: str,
        deactivate_embeddings: bool = True,
    ) -> dict:
        """Soft-delete a student by setting is_active=False.

        Optionally deactivates all embeddings so future edge compiles exclude
        the student completely.
        """
        with self._lock:
            with Session(self._engine) as session:
                stmt = select(Student).where(Student.student_id == student_id)
                student = session.execute(stmt).scalar_one_or_none()
                if student is None:
                    raise ValueError(f"Student not found: {student_id}")

                student.is_active = False
                emb_count = 0
                if deactivate_embeddings:
                    emb_stmt = (
                        update(FaceEmbedding)
                        .where(
                            and_(
                                FaceEmbedding.student_id == student_id,
                                FaceEmbedding.is_active == True,  # noqa: E712
                            )
                        )
                        .values(
                            is_active=False,
                            deactivation_reason="student_deactivated",
                        )
                    )
                    emb_result = session.execute(emb_stmt)
                    emb_count = emb_result.rowcount

                session.commit()
                return {
                    "student_id": student_id,
                    "student_deactivated": True,
                    "embeddings_deactivated": emb_count,
                }

    def reactivate_student(
        self,
        student_id: str,
        reactivate_embeddings: bool = False,
    ) -> dict:
        """Reactivate a student, optionally restoring its deactivated embeddings.

        Only embeddings retired by ``deactivate_student`` are restored. Rows
        retired for other reasons — superseded, drift_healed, slot_evicted —
        stay retired, because reactivating a student is not a mandate to undo
        every unrelated data-quality decision made since.
        """
        with self._lock:
            with Session(self._engine) as session:
                stmt = select(Student).where(Student.student_id == student_id)
                student = session.execute(stmt).scalar_one_or_none()
                if student is None:
                    raise ValueError(f"Student not found: {student_id}")

                student.is_active = True
                emb_count = 0
                if reactivate_embeddings:
                    # Restore only rows retired *by this student's own
                    # deactivation*. An unfiltered update here resurrected every
                    # row ever deactivated for the student — stale duplicates
                    # superseded by later enrollment runs, and outliers the
                    # drift healer had deliberately removed. On a real hub that
                    # turned 47 legitimate embeddings back into 995, silently
                    # undoing drift healing and pushing discarded vectors back
                    # into the next edge bundle.
                    emb_stmt = (
                        update(FaceEmbedding)
                        .where(
                            and_(
                                FaceEmbedding.student_id == student_id,
                                FaceEmbedding.is_active == False,  # noqa: E712
                                FaceEmbedding.deactivation_reason
                                == "student_deactivated",
                            )
                        )
                        .values(is_active=True, deactivation_reason=None)
                    )
                    emb_result = session.execute(emb_stmt)
                    emb_count = emb_result.rowcount

                session.commit()
                return {
                    "student_id": student_id,
                    "student_reactivated": True,
                    "embeddings_reactivated": emb_count,
                }

    def hard_delete_student(self, student_id: str) -> bool:
        """Hard-delete a student record and cascading embeddings."""
        with self._lock:
            with Session(self._engine) as session:
                stmt = select(Student).where(Student.student_id == student_id)
                student = session.execute(stmt).scalar_one_or_none()
                if student is None:
                    return False
                session.delete(student)
                session.commit()
                return True

    def get_active_embeddings(self, student_id: str) -> list[np.ndarray]:
        """Return all active embedding vectors for one student (all sessions)."""
        with self._lock:
            with Session(self._engine) as session:
                stmt = select(FaceEmbedding).where(
                    and_(
                        FaceEmbedding.student_id == student_id,
                        FaceEmbedding.is_active == True,  # noqa: E712
                    )
                )
                rows = session.execute(stmt).scalars().all()
                return [np.array(row.vector, dtype=np.float32) for row in rows]

    def get_enrolled_student_ids(self) -> set[str]:
        """Return the set of all student_ids that have at least one record.

        Used by enroll_batch_incremental() to skip already-enrolled students
        in a single batch query instead of N individual lookups (Q-3).
        """
        with self._lock:
            with Session(self._engine) as session:
                stmt = select(Student.student_id)
                rows = session.execute(stmt).scalars().all()
                return set(rows)

    # ──────────────────────────────────────────────────────────────────────────
    # SESSION MANAGEMENT
    # ──────────────────────────────────────────────────────────────────────────

    def deactivate_old_session(self, student_id: str, session_version: int) -> int:
        """Mark all FaceEmbedding rows for a session as is_active=False.

        Use this to REMOVE an old session from future edge bundle compilations.
        Rows are NOT deleted — they remain for audit trail purposes.

        TEMPORAL NOTE: Under normal temporal versioning, you do NOT call this.
        Both old and new sessions should stay active. Call this only if you
        want to explicitly retire a session (e.g. bad quality enrollment).

        Args:
            student_id:      Institution student ID.
            session_version: The session number to deactivate (e.g. 1).

        Returns:
            Number of rows deactivated.
        """
        with self._lock:
            with Session(self._engine) as session:
                stmt = (
                    update(FaceEmbedding)
                    .where(
                        and_(
                            FaceEmbedding.student_id == student_id,
                            FaceEmbedding.session_version == session_version,
                            FaceEmbedding.is_active == True,  # noqa: E712
                        )
                    )
                    .values(
                        is_active=False,
                        deactivation_reason="old_session_deactivated",
                    )
                )
                result = session.execute(stmt)
                session.commit()
                count = result.rowcount
                logger.info(
                    "Deactivated %d embeddings for %s session_v%d",
                    count,
                    student_id,
                    session_version,
                )
                return count

    # ──────────────────────────────────────────────────────────────────────────
    # INTERNAL HELPERS
    # ──────────────────────────────────────────────────────────────────────────

    def _get_or_create_section(
        self,
        session: Session,
        year: int,
        branch: str,
        section: str,
    ) -> OrganizationNode:
        """Get or create the section OrganizationNode (and its ancestors).

        Path format: "2026/CSE/A" (year/branch/section).
        Creates only the section node directly (ancestors created similarly
        if this is called for each new section — no recursive parent creation
        needed since full_path uniqueness is sufficient for EdgeCompiler).

        Args:
            session: Active SQLAlchemy session (caller manages transaction).
            year:    Academic year integer.
            branch:  Branch code string.
            section: Section letter string.

        Returns:
            OrganizationNode for the section (may be newly created or existing).
        """
        path = f"{year}/{str(branch).strip().upper()}/{str(section).strip().upper()}"
        stmt = select(OrganizationNode).where(OrganizationNode.full_path == path)
        node = session.execute(stmt).scalar_one_or_none()

        if node is not None:
            return node

        # Create new section node
        node = OrganizationNode(
            node_type=NodeType.section,
            name=section,
            full_path=path,
            year_num=year,
        )
        session.add(node)
        session.flush()  # Assign PK without full commit
        logger.info("Created section node: %s", path)
        return node

    @staticmethod
    def _parse_section_path(path: str) -> tuple[int, str, str]:
        """Parse a section path like YEAR/BRANCH/SECTION."""
        normalized = path.strip().strip("/")
        parts = [p.strip() for p in normalized.split("/") if p.strip()]
        if len(parts) != 3:
            raise ValueError(f"target_path must be YEAR/BRANCH/SECTION, got '{path}'")

        try:
            year = int(parts[0])
        except ValueError as e:
            raise ValueError(f"Invalid year in target_path '{path}'") from e

        return year, parts[1].upper(), parts[2].upper()
