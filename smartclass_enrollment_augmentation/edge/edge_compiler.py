"""
SmartClass EAP — Edge Compiler

Compiles FAISS bundles from the Hub (PostgreSQL) database for classroom deployment.

Supports flexible target paths:
  "2026/CSE/CSE/A"  → one section
  "2026/CSE/CSE"    → entire branch
  "2026/CSE"        → entire department
  "2026"            → entire year cohort
  "ALL"             → university-wide bundle

Schema v2 student_map.json supports multiple FAISS positions per student
(temporal multi-session embeddings). Backward-compatible with schema v1
edge nodes via the legacy embedding_idx field.

Usage (CLI):
    python edge/edge_compiler.py --target 2026/CSE/CSE/A --output ./bundles/room_101/
    python edge_compiler.py --target ALL --output ./bundles/university/

Usage (Python):
    from edge.edge_compiler import compile_edge_bundle
    from hub.database_manager import DatabaseManager

    db = DatabaseManager()
    out_path = compile_edge_bundle("2026/CSE/CSE/A", "./room_101_bundle/", db)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

import faiss
import numpy as np

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────────────
# CORE COMPILE FUNCTION
# ──────────────────────────────────────────────────────────────────────────────

def compile_edge_bundle(
    target_path: str,
    output_dir: str,
    db: Any,                      # hub.database_manager.DatabaseManager
    include_inactive: bool = False,
) -> str:
    """Compile a FAISS edge bundle from the Hub database.

    Reads all active embeddings for the given target_path and produces:
      faiss_index.bin      — FAISS IndexFlatIP with 512-dim L2-normalised vectors
      student_map.json     — Schema v2: embedding_indices list per student
      bundle_manifest.json — SHA-256 checksums + metadata

    SCHEMA v2 student_map.json:
      {
        "schema_version": 2,
        "embedding_dim": 512,
        "compiled_at": "ISO8601",
        "target_path": "2026/CSE/CSE/A",
        "students": [
          {
            "id": "CS2026001",
            "name": "...",
            "roll_number": "...",
            "embedding_idx": 0,          ← legacy (schema v1 compat — first idx)
            "embedding_indices": [0],    ← list (schema v2)
            "sessions": [{"version": 1, "faiss_index": 0, "timestamp": "..."}]
          }
        ]
      }

    Args:
        target_path:      Hierarchy path or "ALL".
        output_dir:       Directory to write bundle files into.
        db:               DatabaseManager instance (already connected).
        include_inactive: If True, include inactive embeddings too (default False).

    Returns:
        Absolute path to output_dir.
    """
    os.makedirs(output_dir, exist_ok=True)

    logger.info("Compiling edge bundle for target: %s → %s", target_path, output_dir)

    # ── 1. Resolve target to student list ────────────────────────────────────
    if target_path.upper() == "ALL":
        students = db.get_students_in_subtree("ALL")
    else:
        students = db.get_students_in_subtree(target_path)

    if not students:
        logger.warning(
            "No students found for target '%s' — bundle will be empty", target_path
        )

    logger.info("Found %d active students for '%s'", len(students), target_path)

    # ── 2. Build FAISS index and student_map ─────────────────────────────────
    index = faiss.IndexFlatIP(512)
    student_records: list[dict] = []
    faiss_pos = 0
    enrolled_count = 0

    for student in students:
        emb_arrays = db.get_active_embeddings(student.student_id)

        if not emb_arrays:
            logger.warning(
                "Student %s has no active embeddings — skipping", student.student_id
            )
            continue

        embedding_indices: list[int] = []
        sessions: list[dict] = []

        for emb_vec in emb_arrays:
            arr = np.asarray(emb_vec, dtype=np.float32)
            if arr.shape != (512,):
                logger.warning(
                    "Bad embedding shape %s for %s — skipping",
                    arr.shape, student.student_id,
                )
                continue

            # Ensure L2-normalised before adding to IndexFlatIP
            norm = float(np.linalg.norm(arr))
            if norm > 1e-10:
                arr = arr / norm

            index.add(arr.reshape(1, -1))
            embedding_indices.append(faiss_pos)
            sessions.append({
                "faiss_index": faiss_pos,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            faiss_pos += 1

        if not embedding_indices:
            continue

        student_records.append({
            "id":               student.student_id,
            "name":             student.name,
            "roll_number":      student.roll_number,
            # Schema v2: list of indices (multi-session support)
            "embedding_indices": embedding_indices,
            # Schema v1 backward compat: single int (first index)
            "embedding_idx":    embedding_indices[0],
            "sessions":         sessions,
        })
        enrolled_count += 1

    logger.info(
        "FAISS index built: %d vectors for %d students", faiss_pos, enrolled_count
    )

    # ── 3. Build student_map schema v2 ───────────────────────────────────────
    student_map = {
        "schema_version":  2,
        "embedding_dim":   512,
        "compiled_at":     datetime.now(timezone.utc).isoformat(),
        "target_path":     target_path,
        "total_students":  enrolled_count,
        "total_vectors":   faiss_pos,
        "students":        student_records,
    }

    # ── 4. Write bundle files ─────────────────────────────────────────────────
    index_path    = os.path.join(output_dir, "faiss_index.bin")
    map_path      = os.path.join(output_dir, "student_map.json")
    manifest_path = os.path.join(output_dir, "bundle_manifest.json")

    faiss.write_index(index, index_path)
    logger.info("Wrote FAISS index: %s", index_path)

    with open(map_path, "w", encoding="utf-8") as f:
        json.dump(student_map, f, indent=2, ensure_ascii=False)
    logger.info("Wrote student_map.json: %s", map_path)

    # ── 5. Compute checksums and write manifest ───────────────────────────────
    manifest = {
        "schema_version": 2,
        "compiled_at": student_map["compiled_at"],
        "target_path": target_path,
        "total_students": enrolled_count,
        "total_vectors": faiss_pos,
        "files": {
            "faiss_index.bin": _sha256(index_path),
            "student_map.json": _sha256(map_path),
        },
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    logger.info("Wrote bundle_manifest.json: %s", manifest_path)

    abs_output = os.path.abspath(output_dir)
    logger.info(
        "Edge bundle compiled → %s  (%d students, %d FAISS vectors)",
        abs_output, enrolled_count, faiss_pos,
    )
    return abs_output


def compile_edge_bundles(
    targets: list[str],
    output_root: str,
    db: Any,
) -> dict[str, str]:
    """Compile multiple target bundles in one invocation.

    Each target is compiled into a deterministic subdirectory under output_root.
    Returns a mapping of target_path -> compiled_output_dir.
    """
    os.makedirs(output_root, exist_ok=True)
    results: dict[str, str] = {}
    for target in targets:
        target_norm = target.strip().strip("/")
        if not target_norm:
            continue
        dirname = target_norm.replace("/", "__")
        out_dir = os.path.join(output_root, dirname)
        results[target_norm] = compile_edge_bundle(target_norm, out_dir, db)
    return results


# ──────────────────────────────────────────────────────────────────────────────
# REVERSE MAP (for runtime edge node lookups)
# ──────────────────────────────────────────────────────────────────────────────

def get_reverse_map(student_map: dict) -> dict[int, dict]:
    """Build a FAISS-position → student-record reverse lookup dict.

    Handles both schema v1 (embedding_idx: int) and schema v2
    (embedding_indices: list) for backward compatibility.

    Edge node usage:
        distances, indices = faiss_index.search(query_emb, k=1)
        faiss_pos = int(indices[0][0])
        reverse_map = get_reverse_map(student_map)
        matched_student = reverse_map.get(faiss_pos)

    Args:
        student_map: Parsed student_map.json dict (any schema version).

    Returns:
        Dict mapping FAISS position (int) → student record (dict).
    """
    reverse: dict[int, dict] = {}
    for record in student_map.get("students", []):
        # Schema v2: embedding_indices (list)
        indices = record.get("embedding_indices")
        if indices and isinstance(indices, list):
            for idx in indices:
                reverse[int(idx)] = record
        else:
            # Schema v1 fallback: embedding_idx (single int)
            idx = record.get("embedding_idx")
            if idx is not None:
                reverse[int(idx)] = record
    return reverse


# ──────────────────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────────────────

def _sha256(path: str) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ──────────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────────

def _cli() -> None:
    """Command-line interface for the edge compiler."""
    parser = argparse.ArgumentParser(
        description="SmartClass EAP — Compile FAISS edge bundle from Hub database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python edge/edge_compiler.py --target 2026/CSE/CSE/A --output ./bundles/room_101/
  python edge/edge_compiler.py --target 2026/CSE/CSE   --output ./bundles/cse_dept/
  python edge/edge_compiler.py --target ALL             --output ./bundles/university/
        """,
    )
    parser.add_argument(
        "--target",
        required=False,
        help="Single hierarchy path (e.g. '2026/CSE/CSE/A') or 'ALL'",
    )
    parser.add_argument(
        "--targets",
        required=False,
        help="Comma-separated list of targets to compile in one run",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output directory for the compiled FAISS bundle",
    )
    parser.add_argument(
        "--db-url",
        default=None,
        help="PostgreSQL URL (default: DATABASE_URL env var)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    args = parser.parse_args()

    if not args.target and not args.targets:
        parser.error("Provide --target or --targets")
    if args.target and args.targets:
        parser.error("Use only one of --target or --targets")

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        from hub.database_manager import DatabaseManager
        db = DatabaseManager(args.db_url)
    except Exception as e:
        print(f"[ERROR] Could not connect to database: {e}")
        raise SystemExit(1)

    try:
        if args.targets:
            targets = [t.strip() for t in args.targets.split(",") if t.strip()]
            if not targets:
                parser.error("--targets did not include any valid paths")
            out_map = compile_edge_bundles(targets, args.output, db)
            for target, out in out_map.items():
                print(f"[OK] Edge bundle compiled [{target}] → {out}")
        else:
            out = compile_edge_bundle(args.target, args.output, db)
            print(f"[OK] Edge bundle compiled → {out}")
    except Exception as e:
        print(f"[ERROR] Compilation failed: {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    _cli()
