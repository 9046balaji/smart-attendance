"""Student-map migration helpers for FAISS bundle compatibility."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def _coerce_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalize_student_record(record: dict[str, Any], index: int) -> dict[str, Any]:
    """Normalize one student record to schema v1 fields."""
    sid = str(record.get("id") or record.get("student_id") or "").strip()
    name = str(record.get("name", "")).strip()
    roll_number = str(record.get("roll_number", "")).strip()
    branch = str(record.get("branch") or record.get("department") or "").strip()
    year = _coerce_int(record.get("year"), 0)
    section = str(record.get("section", "")).strip()
    dob = str(record.get("dob", "")).strip()

    out = {
        "id": sid,
        "name": name,
        "roll_number": roll_number,
        "branch": branch,
        "year": year,
        "section": section,
        "dob": dob,
        "augmentation_used": bool(record.get("augmentation_used", False)),
        "embedding_idx": _coerce_int(record.get("embedding_idx"), index),
        "variant_count": _coerce_int(record.get("variant_count"), 0),
        "source_quality_score": float(record.get("source_quality_score", 0.0) or 0.0),
        "enrollment_timestamp": str(record.get("enrollment_timestamp", "")),
    }
    return out


def migrate_student_map_payload(
    raw_map: Any,
    *,
    embedding_dim: int,
    model_name: str = "unknown",
    target_schema_version: int = 1,
) -> dict[str, Any]:
    """Migrate legacy/list/envelope student_map payload into schema envelope."""
    if target_schema_version != 1:
        raise ValueError("Only schema_version=1 is currently supported")

    students: list[dict[str, Any]]

    if isinstance(raw_map, dict) and int(raw_map.get("schema_version", 0) or 0) >= 1:
        payload = deepcopy(raw_map)
        base_students = payload.get("students")
        if not isinstance(base_students, list):
            raise ValueError("Existing envelope must contain students[] list")
        students = [normalize_student_record(s, i) for i, s in enumerate(base_students)]
        payload["students"] = sorted(
            students, key=lambda s: int(s.get("embedding_idx", 0))
        )
        payload["schema_version"] = 1
        payload["embedding_dim"] = int(
            payload.get("embedding_dim", embedding_dim) or embedding_dim
        )
        payload["model"] = str(payload.get("model", model_name) or model_name)
        return payload

    if isinstance(raw_map, list):
        students = [normalize_student_record(s, i) for i, s in enumerate(raw_map)]
    elif isinstance(raw_map, dict):
        try:
            ordered = sorted(raw_map.items(), key=lambda item: int(item[0]))
        except (TypeError, ValueError):
            raise ValueError("Unsupported legacy dict format for student_map")
        students = [
            normalize_student_record(record, i) for i, (_, record) in enumerate(ordered)
        ]
    else:
        raise ValueError("student_map must be list or object")

    return {
        "schema_version": 1,
        "model": model_name,
        "embedding_dim": int(embedding_dim),
        "students": students,
    }
