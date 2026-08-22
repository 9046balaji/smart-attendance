"""
SmartClass EAP — Hub Database ORM Models

SQLAlchemy 2.0 models using Mapped / mapped_column with pgvector support.

TEMPORAL VERSIONING STRATEGY:
  Each student enrollment creates FaceEmbedding rows with session_version=1.
  When a student's photo is updated 6 months later, new rows are inserted with
  session_version=2 (the old rows stay is_active=True — they are not deleted).
  The EdgeCompiler includes ALL active embeddings for each student, so the FAISS
  index will contain BOTH the v1 and v2 embeddings. This means:
  - Old-look face (Jan 2026) → still searchable via FAISS position from v1
  - New-look face (Jul 2026) → searchable via FAISS position from v2
  - Identity drift over a 4-year degree is handled automatically.
  Use deactivate_old_session() only if you want to REMOVE a session.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

try:
    from pgvector.sqlalchemy import Vector

    _PGVECTOR_OK = True
except ImportError:
    # Fallback: store embeddings as text if pgvector not installed.
    # DatabaseManager will handle the conversion.
    Vector = None  # type: ignore[assignment,misc]
    _PGVECTOR_OK = False


# ──────────────────────────────────────────────────────────────────────────────
# DECLARATIVE BASE
# ──────────────────────────────────────────────────────────────────────────────


class Base(DeclarativeBase):
    pass


# ──────────────────────────────────────────────────────────────────────────────
# ENUMS
# ──────────────────────────────────────────────────────────────────────────────


class NodeType(enum.Enum):
    university = "university"
    year = "year"
    branch = "branch"
    section = "section"


# ──────────────────────────────────────────────────────────────────────────────
# ORGANIZATION NODE (self-referencing hierarchy)
# ──────────────────────────────────────────────────────────────────────────────


class OrganizationNode(Base):
    """Hierarchical node: university → year → branch → section.

    full_path is a slash-joined string, e.g. "2026/CSE/A".
    This allows O(1) lookup by path (indexed) without tree traversals.

    Self-referencing: each node has an optional parent_id pointing to another
    OrganizationNode. Root nodes (university level) have parent_id=None.
    """

    __tablename__ = "organization_node"
    __table_args__ = (
        UniqueConstraint("full_path", name="uq_org_node_path"),
        Index(
            "ix_org_path_prefix",
            "full_path",
            postgresql_ops={"full_path": "text_pattern_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    node_type: Mapped[NodeType] = mapped_column(
        SAEnum(NodeType, name="node_type_enum"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organization_node.id", ondelete="SET NULL"),
        nullable=True,
    )
    full_path: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    year_num: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")

    # Relationships
    children: Mapped[list[OrganizationNode]] = relationship(
        "OrganizationNode",
        back_populates="parent",
        foreign_keys=[parent_id],
    )
    parent: Mapped[OrganizationNode | None] = relationship(
        "OrganizationNode",
        back_populates="children",
        remote_side="OrganizationNode.id",
        foreign_keys=[parent_id],
    )
    students: Mapped[list[Student]] = relationship("Student", back_populates="section")


# ──────────────────────────────────────────────────────────────────────────────
# STUDENT
# ──────────────────────────────────────────────────────────────────────────────


class Student(Base):
    """Enrolled student.

    student_id is the institution's identifier (e.g. "CS2026001"), distinct
    from the internal UUID primary key. All external lookups use student_id.
    """

    __tablename__ = "student"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    roll_number: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    dob: Mapped[str | None] = mapped_column(String(20), nullable=True)
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organization_node.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", onupdate="now()"
    )

    # Relationships
    section: Mapped[OrganizationNode | None] = relationship(
        "OrganizationNode", back_populates="students"
    )
    # passive_deletes=True defers child removal to the database's
    # ON DELETE CASCADE on face_embedding.student_id.
    #
    # Without it SQLAlchemy's default de-association runs first and issues
    #     UPDATE face_embedding SET student_id = NULL
    # which violates the NOT NULL constraint, so hard_delete_student() failed
    # outright with NotNullViolation and no student could ever be hard-deleted.
    embeddings: Mapped[list[FaceEmbedding]] = relationship(
        "FaceEmbedding",
        back_populates="student_rel",
        cascade="all, delete",
        passive_deletes=True,
    )


# ──────────────────────────────────────────────────────────────────────────────
# FACE EMBEDDING (one row per variant embedding)
# ──────────────────────────────────────────────────────────────────────────────


def _build_vector_column() -> mapped_column:  # type: ignore[return]
    """Return the correct column type based on pgvector availability."""
    if _PGVECTOR_OK and Vector is not None:
        return mapped_column(Vector(512), nullable=False)
    # Fallback: JSON-serialised list stored as text (limited — for dev without PG)
    from sqlalchemy import Text

    return mapped_column(Text, nullable=False)


class FaceEmbedding(Base):
    """One face embedding variant for a student.

    Each student has MANY embedding rows — one per accepted augmented variant.
    (EmbeddingAggregator used to centroid-merge; the Hub keeps every variant.)

    TEMPORAL VERSIONING:
      session_version=1: initial enrollment batch (typically Jan of year)
      session_version=2: 6-month face update (typically Jul of same year)
      session_version=3: following year update, etc.

      ALL sessions remain is_active=True unless explicitly deactivated via
      DatabaseManager.deactivate_old_session(). The EdgeCompiler includes ALL
      active embeddings so the FAISS index covers all appearance variations.

    model_version: tracks which ONNX model produced this embedding.
      Embedding spaces are model-specific — never mix embeddings from
      different model versions in the same FAISS index.
    """

    __tablename__ = "face_embedding"
    __table_args__ = (
        Index("ix_fe_student_active", "student_id", "is_active"),
        Index("ix_fe_session_lookup", "student_id", "session_version", "is_active"),
        Index("ix_fe_pool_slot", "student_id", "slot_type", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    student_id: Mapped[str] = mapped_column(
        String(50),
        ForeignKey("student.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # vector(512) column via pgvector — L2-normalised float32 ArcFace embedding
    # (falls back to Text if pgvector not installed, for local dev only)
    vector: Mapped[object] = _build_vector_column()  # type: ignore[assignment]

    session_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    enrollment_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default="now()")
    quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    variant_count: Mapped[int] = mapped_column(Integer, default=0)
    source_img_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_version: Mapped[str] = mapped_column(String(100), default="w600k_mbf.onnx")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    # Temporal session identifier (1=initial, 2=6mo update, 3=next-year, ...)
    session_version: Mapped[int] = mapped_column(Integer, default=1)

    # ── LRU sub-center pool (P2-1) ────────────────────────────────────────────
    # Slot 0 is the locked anchor from the enrollment photo and is never
    # evicted. Slots 1..max_dynamic_slots hold adaptive appearance variants
    # promoted from verified classroom observations. match_count and
    # last_matched_at drive the LRU eviction policy in hub/lru_subcenter_pool.py;
    # without them every slot scores zero and eviction is arbitrary.
    slot_type: Mapped[str] = mapped_column(String(16), default="dynamic", nullable=False)
    slot_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_matched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Why this row was deactivated. NULL while active.
    #
    # Reactivating a student must restore only what that student's own
    # deactivation removed. Rows retired for unrelated reasons — superseded by
    # a later enrollment run, removed by the drift healer as outliers, or
    # evicted from an LRU pool slot — must stay retired, otherwise
    # reactivation silently undoes drift healing and reintroduces embeddings
    # that were deliberately discarded.
    #
    #   student_deactivated | superseded | drift_healed | slot_evicted
    deactivation_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Relationship
    student_rel: Mapped[Student] = relationship("Student", back_populates="embeddings")
