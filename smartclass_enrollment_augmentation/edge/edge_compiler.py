"""
SmartClass EAP — Edge Compiler

Compiles FAISS bundles from the Hub (PostgreSQL) database for classroom deployment.

Supports flexible target paths:
    "2026/CSE/A"  → one section
    "2026/CSE"    → entire branch
  "2026"            → entire year cohort
  "ALL"             → university-wide bundle

Schema v2 student_map.json supports multiple FAISS positions per student
(temporal multi-session embeddings). Backward-compatible with schema v1
edge nodes via the legacy embedding_idx field.

Usage (CLI):
    python edge/edge_compiler.py --target 2026/CSE/A --output ./bundles/room_101/
    python edge_compiler.py --target ALL --output ./bundles/university/

Usage (Python):
    from edge.edge_compiler import compile_edge_bundle
    from hub.database_manager import DatabaseManager

    db = DatabaseManager()
    out_path = compile_edge_bundle("2026/CSE/A", "./room_101_bundle/", db)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import faiss
import numpy as np

from pipeline.spherical_kmeans import spherical_kmeans

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────────────
# CORE COMPILE FUNCTION
# ──────────────────────────────────────────────────────────────────────────────


def compile_edge_bundle(
    target_path: str,
    output_dir: str,
    db: Any,  # hub.database_manager.DatabaseManager
    include_inactive: bool = False,
    aggregation_mode: str = "sub-center",
    sub_center_count: int = 3,
    kmeans_random_state: int = 42,
    kmeans_max_iter: int = 20,
    hnsw_M: int = 32,
    hnsw_efConstruction: int = 200,
    hnsw_efSearch: int = 64,
    use_hnsw: bool = True,
    index_type: str = "hnsw",
) -> str:
    """Compile a FAISS edge bundle from the Hub database.

    Reads all active embeddings for the given target_path and produces:
      faiss_index.bin      — FAISS index with 512-dim L2-normalised vectors
      student_map.json     — Schema v2: embedding_indices list per student
      bundle_manifest.json — SHA-256 checksums + metadata

    P0-3: Uses IndexHNSWFlat by default for O(log N) search at edge nodes.

    SCHEMA v2 student_map.json:
      {
        "schema_version": 2,
        "embedding_dim": 512,
        "compiled_at": "ISO8601",
        "target_path": "2026/CSE/A",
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
        aggregation_mode: "sub-center" (default) to cluster each student's
                          variants into `sub_center_count` spherical-k-means
                          sub-centers — the canonical edge layout, identical to
                          what SubCenterEmbeddingAggregator writes at enrollment;
                          "all" to add every active embedding row; or
                          "session-centroid" to add one averaged centroid per
                          session (collapses pose variance — kept for legacy
                          bundles only).
        sub_center_count: K for "sub-center" mode. Default 3 (frontal / left /
                          right profile).
        kmeans_random_state: Seed for sub-center clustering. Must match the
                          enrollment aggregator's seed for a recompiled bundle
                          to reproduce the enrolled vectors.
        kmeans_max_iter:  Max spherical k-means iterations.
        hnsw_M:           HNSW graph connectivity (P0-3). Default 32.
        hnsw_efConstruction: Build-time search depth. Default 200.
        hnsw_efSearch:    Query-time search depth. Default 64.
        use_hnsw:         If True, use IndexHNSWFlat; else IndexFlatIP.

    Returns:
        Absolute path to output_dir.
    """
    os.makedirs(output_dir, exist_ok=True)

    logger.info("Compiling edge bundle for target: %s → %s", target_path, output_dir)
    logger.info("Embedding aggregation mode: %s", aggregation_mode)

    # ── 1. Resolve target to student list ────────────────────────────────────
    if target_path.upper() == "ALL":
        students = db.get_students_in_subtree("ALL")
    else:
        students = db.get_students_in_subtree(target_path)

    if not students:
        logger.warning("No students found for target '%s' — bundle will be empty", target_path)

    logger.info("Found %d active students for '%s'", len(students), target_path)
    all_embedding_rows = db.get_active_embedding_rows_for_target(target_path)

    faiss.omp_set_num_threads(os.cpu_count() or 4)

    # ── 2. Collect vectors and build student_map ─────────────────────────────
    # Vectors are gathered first and added to the index in one batch after the
    # loop. IndexHNSWSQ trains a scalar quantizer from the data, so it must see
    # the full set before any add() — an incremental add() would raise
    # "Index not trained".
    pending_vectors: list[np.ndarray] = []
    student_records: list[dict] = []
    faiss_pos = 0
    enrolled_count = 0

    for student in students:
        emb_rows = all_embedding_rows.get(student.student_id, [])

        if not emb_rows:
            logger.warning("Student %s has no active embeddings — skipping", student.student_id)
            continue

        embedding_indices: list[int] = []
        sessions: list[dict] = []

        rows_to_index: list[dict] = []
        if aggregation_mode == "all":
            rows_to_index = emb_rows
        elif aggregation_mode == "session-centroid":
            by_session: dict[int, list[np.ndarray]] = defaultdict(list)
            session_timestamps: dict[int, str] = {}
            for row in emb_rows:
                session_version = int(row.get("session_version", 1))
                vec = np.asarray(row.get("vector"), dtype=np.float32)
                if vec.shape != (512,):
                    logger.warning(
                        "Bad embedding shape %s for %s — skipping",
                        vec.shape,
                        student.student_id,
                    )
                    continue
                by_session[session_version].append(vec)
                ts = (row.get("timestamp") or "").strip()
                if ts:
                    session_timestamps[session_version] = ts

            for session_version in sorted(by_session.keys()):
                centroid = _compute_session_centroid(by_session[session_version])
                rows_to_index.append(
                    {
                        "vector": centroid,
                        "session_version": session_version,
                        "timestamp": session_timestamps.get(session_version, ""),
                        "source_count": len(by_session[session_version]),
                    }
                )
        elif aggregation_mode == "sub-center":
            # Canonical edge layout (P0-2 yaw invariance): cluster every active
            # variant of this student into K sub-centers so a profile probe can
            # match its own pose cluster instead of being rejected against one
            # collapsed average.
            #
            # Row order does not matter here: spherical_kmeans initializes from
            # the vector contents (farthest-point selection), not from row
            # indices, so this reproduces enrollment's sub-centers even though
            # the Hub returns rows ordered by a uuid4 primary key rather than in
            # generation order. That equivalence is asserted by
            # tests/test_edge_hub_fixes.py::TestSubCenterOrderInvariance.
            variant_vectors: list[np.ndarray] = []
            latest_session = 1
            latest_timestamp = ""
            for row in emb_rows:
                vec = _l2_normalize(np.asarray(row.get("vector"), dtype=np.float32))
                if vec.shape != (512,):
                    logger.warning(
                        "Bad embedding shape %s for %s — skipping",
                        vec.shape,
                        student.student_id,
                    )
                    continue
                variant_vectors.append(vec)
                latest_session = max(latest_session, int(row.get("session_version", 1)))
                ts = (row.get("timestamp") or "").strip()
                if ts:
                    latest_timestamp = ts

            if variant_vectors:
                matrix = np.vstack(variant_vectors).astype(np.float32)
                sub_centers, _labels = spherical_kmeans(
                    matrix,
                    sub_center_count,
                    random_state=kmeans_random_state,
                    max_iter=kmeans_max_iter,
                )
                for sub_center in sub_centers:
                    rows_to_index.append(
                        {
                            "vector": np.asarray(sub_center, dtype=np.float32),
                            "session_version": latest_session,
                            "timestamp": latest_timestamp,
                            "source_count": len(variant_vectors),
                        }
                    )
        else:
            raise ValueError(
                f"Unsupported aggregation_mode '{aggregation_mode}'. "
                "Use 'sub-center', 'all' or 'session-centroid'."
            )

        for row in rows_to_index:
            arr = _l2_normalize(np.asarray(row.get("vector"), dtype=np.float32))
            if arr.shape != (512,):
                logger.warning(
                    "Bad embedding shape %s for %s — skipping",
                    arr.shape,
                    student.student_id,
                )
                continue

            pending_vectors.append(arr)
            embedding_indices.append(faiss_pos)
            sessions.append(
                {
                    "version": int(row.get("session_version", 1)),
                    "faiss_index": faiss_pos,
                    "timestamp": row.get("timestamp") or datetime.now(timezone.utc).isoformat(),
                    "source_count": int(row.get("source_count", 1)),
                }
            )
            faiss_pos += 1

        if not embedding_indices:
            continue

        student_records.append(
            {
                "id": student.student_id,
                "name": student.name,
                "roll_number": student.roll_number,
                # Schema v2: list of indices (multi-session support)
                "embedding_indices": embedding_indices,
                # Schema v1 backward compat: single int (first index)
                "embedding_idx": embedding_indices[0],
                "sessions": sessions,
                # How many vectors this student occupies under the active
                # aggregation. An edge node reads this to know a top-1 hit is
                # one pose cluster of the identity, not the whole identity.
                "sub_center_count": (
                    len(embedding_indices) if aggregation_mode == "sub-center" else None
                ),
            }
        )
        enrolled_count += 1

    index, resolved_index_type = _build_index(
        index_type=index_type,
        use_hnsw=use_hnsw,
        hnsw_M=hnsw_M,
        hnsw_efConstruction=hnsw_efConstruction,
        hnsw_efSearch=hnsw_efSearch,
    )

    if pending_vectors:
        matrix = np.vstack(pending_vectors).astype(np.float32)
        if not index.is_trained:
            # Scalar-quantized indexes learn their per-dimension ranges here.
            index.train(matrix)
        index.add(matrix)

    logger.info(
        "FAISS index built: %d vectors for %d students (%s)",
        faiss_pos,
        enrolled_count,
        resolved_index_type,
    )

    # ── 3. Build student_map schema v2 ───────────────────────────────────────
    student_map = {
        "schema_version": 2,
        "embedding_dim": 512,
        "compiled_at": datetime.now(timezone.utc).isoformat(),
        "target_path": target_path,
        "aggregation_mode": aggregation_mode,
        "sub_center_count": sub_center_count if aggregation_mode == "sub-center" else None,
        "total_students": enrolled_count,
        "total_vectors": faiss_pos,
        "students": student_records,
    }

    # ── 4. Write bundle files ─────────────────────────────────────────────────
    index_path = os.path.join(output_dir, "faiss_index.bin")
    map_path = os.path.join(output_dir, "student_map.json")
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
        "aggregation_mode": aggregation_mode,
        # Vectors-per-student under this aggregation. Without it an edge node
        # cannot tell a 3-sub-center bundle from a 3-session bundle and would
        # mis-read its own index layout.
        "sub_center_count": sub_center_count if aggregation_mode == "sub-center" else None,
        "total_students": enrolled_count,
        "total_vectors": faiss_pos,
        # The index class an edge node will actually load, plus the search
        # parameters it needs to reproduce the intended recall. Without these
        # a node cannot tell IndexHNSWFlat from IndexFlatIP and has no basis
        # for setting efSearch.
        "index": {
            "type": resolved_index_type,
            "metric": "METRIC_INNER_PRODUCT",
            "dim": 512,
            "hnsw_M": hnsw_M if resolved_index_type != "IndexFlatIP" else None,
            "hnsw_efConstruction": (
                hnsw_efConstruction if resolved_index_type != "IndexFlatIP" else None
            ),
            "hnsw_efSearch": hnsw_efSearch if resolved_index_type != "IndexFlatIP" else None,
        },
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
        abs_output,
        enrolled_count,
        faiss_pos,
    )
    return abs_output


def _build_index(
    *,
    index_type: str,
    use_hnsw: bool,
    hnsw_M: int,
    hnsw_efConstruction: int,
    hnsw_efSearch: int,
) -> tuple[Any, str]:
    """Construct the FAISS index for a bundle.

    Returns the index and the concrete class name actually built, so the
    manifest can record what an edge node will load rather than what was
    requested.
    """
    if index_type == "hnsw_sq8":
        # IndexHNSWSQ's constructor is (d, qtype, M, metric) — it does NOT take
        # a quantizer object. The index is untrained on construction; the caller
        # must train() it on the full vector set before the first add().
        index = faiss.IndexHNSWSQ(
            512,
            faiss.ScalarQuantizer.QT_8bit,
            hnsw_M,
            faiss.METRIC_INNER_PRODUCT,
        )
        index.hnsw.efConstruction = hnsw_efConstruction
        index.hnsw.efSearch = hnsw_efSearch
        logger.info(
            "HNSW SQ8 quantized index: M=%d, efConstruction=%d, efSearch=%d "
            "(~75%% memory reduction vs float32)",
            hnsw_M,
            hnsw_efConstruction,
            hnsw_efSearch,
        )
        return index, "IndexHNSWSQ"

    if use_hnsw or index_type == "hnsw":
        index = faiss.IndexHNSWFlat(512, hnsw_M, faiss.METRIC_INNER_PRODUCT)
        index.hnsw.efConstruction = hnsw_efConstruction
        index.hnsw.efSearch = hnsw_efSearch
        logger.info(
            "HNSW index: M=%d, efConstruction=%d, efSearch=%d",
            hnsw_M,
            hnsw_efConstruction,
            hnsw_efSearch,
        )
        return index, "IndexHNSWFlat"

    return faiss.IndexFlatIP(512), "IndexFlatIP"


def compile_edge_bundles(
    targets: list[str],
    output_root: str,
    db: Any,
    aggregation_mode: str = "sub-center",
    index_type: str = "hnsw",
    hnsw_efSearch: int = 64,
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
        results[target_norm] = compile_edge_bundle(
            target_norm,
            out_dir,
            db,
            aggregation_mode=aggregation_mode,
            index_type=index_type,
            hnsw_efSearch=hnsw_efSearch,
        )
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


def _l2_normalize(arr: np.ndarray) -> np.ndarray:
    """L2-normalize a 512-d vector if non-zero norm."""
    norm = float(np.linalg.norm(arr))
    if norm > 1e-10:
        return arr / norm
    return arr


def _compute_session_centroid(embeddings: list[np.ndarray]) -> np.ndarray:
    """Compute one normalized centroid vector from many embeddings.

    Uses arithmetic mean followed by L2-normalization (fast path).  When the
    pre-normalization norm drops below 0.5, the session has high angular spread
    (e.g. mixes frontal + extreme profile shots) and a warning is emitted so
    operators can decide whether to split the session by pose cluster instead.

    For the full geodesic fix (SVD-based dominant direction), use
    _compute_geodesic_session_centroid() — ship that once the warning fires
    regularly in production logs.
    """
    matrix = np.vstack([np.asarray(e, dtype=np.float32) for e in embeddings])
    centroid = matrix.mean(axis=0).astype(np.float32)
    pre_norm = float(np.linalg.norm(centroid))
    if pre_norm < 0.5:
        import logging as _logging

        _logging.getLogger(__name__).warning(
            "_compute_session_centroid: pre-normalization norm=%.4f for a %d-embedding "
            "session — high angular spread detected. The arithmetic mean is distorting "
            "the centroid direction. Consider splitting sessions by pose cluster or "
            "switching to _compute_geodesic_session_centroid().",
            pre_norm,
            len(embeddings),
        )
    return centroid / pre_norm if pre_norm > 1e-10 else centroid


def _compute_geodesic_session_centroid(embeddings: list[np.ndarray]) -> np.ndarray:
    """Geodesic SVD-based centroid: more accurate for high-variance sessions.

    Extracts the dominant singular vector of the embedding matrix via SVD.
    This is the direction that best aligns with all session embeddings on the
    unit hypersphere, avoiding the magnitude-shrinkage problem of arithmetic
    mean.  Use when _compute_session_centroid() emits the angular-spread warning
    regularly.

    Math: For matrix M (n_embeddings x 512), SVD gives M = U Σ Vᵀ.
    The first row of Vᵀ (vh[0]) is the principal direction in embedding space.
    Sign-flip ensures it points toward the same hemisphere as embeddings[0].
    """
    matrix = np.vstack([np.asarray(e, dtype=np.float32) for e in embeddings])
    _, _, vh = np.linalg.svd(matrix, full_matrices=False)
    principal = vh[0].astype(np.float32)
    # Ensure consistent hemisphere (flip if pointing away from first embedding)
    if float(np.dot(principal, matrix[0])) < 0:
        principal = -principal
    return principal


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
    python edge/edge_compiler.py --target 2026/CSE/A --output ./bundles/room_101/
    python edge/edge_compiler.py --target 2026/CSE   --output ./bundles/cse_branch/
  python edge/edge_compiler.py --target ALL             --output ./bundles/university/
        """,
    )
    parser.add_argument(
        "--target",
        required=False,
        help="Single hierarchy path (e.g. '2026/CSE/A') or 'ALL'",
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
        "--aggregation",
        choices=["sub-center", "all", "session-centroid"],
        default="sub-center",
        help=(
            "Embedding aggregation mode: 'sub-center' (default) stores K=3 "
            "spherical-k-means sub-centers per student, matching enrollment; "
            "'all' keeps every active embedding; 'session-centroid' stores one "
            "centroid per session (collapses pose variance)"
        ),
    )
    parser.add_argument(
        "--index-type",
        choices=["hnsw", "hnsw_sq8", "flat"],
        default="hnsw",
        help=(
            "FAISS index: 'hnsw' (default, O(log N) search), 'hnsw_sq8' "
            "(8-bit scalar quantization, ~75%% less memory), 'flat' (exact)"
        ),
    )
    parser.add_argument(
        "--ef-search",
        type=int,
        default=64,
        help="HNSW query-time search depth; higher = better recall (default: 64)",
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
            out_map = compile_edge_bundles(
                targets,
                args.output,
                db,
                aggregation_mode=args.aggregation,
                index_type=args.index_type,
                hnsw_efSearch=args.ef_search,
            )
            for target, out in out_map.items():
                print(f"[OK] Edge bundle compiled [{target}] → {out}")
        else:
            out = compile_edge_bundle(
                args.target,
                args.output,
                db,
                aggregation_mode=args.aggregation,
                index_type=args.index_type,
                hnsw_efSearch=args.ef_search,
            )
            print(f"[OK] Edge bundle compiled → {out}")
    except Exception as e:
        print(f"[ERROR] Compilation failed: {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    _cli()
