"""
Section-scoped FAISS Index Management

Implements section-specific face recognition indices to ensure
attendance is only marked for students within the current section.
"""

import hashlib
import json
import logging
import os
import struct
import threading
from pathlib import Path

# Deferred import: this module sits on the `import app.main` path, so the
# cost below was paid by every uvicorn worker at startup regardless of
# whether it ever ran this code. See app/core/lazy.py for the measurements.
# faiss: +36 MB, 0.32s
from app.core.lazy import lazy_import

faiss = lazy_import("faiss")
import numpy as np

logger = logging.getLogger(__name__)

# Q-1 fix: channel name must match what enrollment.py publishes.
_FAISS_UPDATE_CHANNEL = "faiss_update"

# Thread used by subscribe_to_faiss_updates() — kept for single-subscriber enforcement.
_subscriber_thread: threading.Thread | None = None
_subscriber_lock = threading.Lock()

# Project paths — handle both Docker (/app/app/...) and local (services/app/...) layouts
_parents = Path(__file__).resolve().parents
_root_dir = next((p for p in _parents if (p / "smartclass_enrollment_augmentation").exists() or (p / "src").exists()), _parents[-1])
DATA_DIR = (
    Path(os.environ["DATA_DIR"])
    if "DATA_DIR" in os.environ
    else _root_dir / "data"
)
SECTION_INDEX_DIR = DATA_DIR / "section_indices"

# Thread lock for FAISS operations
_faiss_lock = threading.Lock()


def compute_bundle_sha256(index_bytes: bytes) -> str:
    """Compute SHA-256 hash for a compiled FAISS vector index bundle."""
    if not index_bytes:
        return ""
    return hashlib.sha256(index_bytes).hexdigest()


def _get_section_index_path(section_id: str) -> Path:

    """Get the FAISS index path for a section."""
    # Sanitize section_id to create valid filename
    sanitized = section_id.replace("/", "_").replace("\\", "_")
    return SECTION_INDEX_DIR / f"section_{sanitized}_index.bin"


def _get_section_map_path(section_id: str) -> Path:
    """Get the student map path for a section."""
    sanitized = section_id.replace("/", "_").replace("\\", "_")
    return SECTION_INDEX_DIR / f"section_{sanitized}_map.json"


def _ensure_section_dir():
    """Ensure section index directory exists."""
    SECTION_INDEX_DIR.mkdir(parents=True, exist_ok=True)


def _stable_int_id(student_id: str) -> int:
    """Generate a stable positive integer ID from a student_id string."""
    digest = hashlib.sha256(student_id.encode("utf-8")).digest()
    int_id = struct.unpack(">Q", digest[:8])[0] & 0x7FFFFFFFFFFFFFFF
    return int_id


def _load_section_student_map(section_id: str) -> list[dict]:
    """Load student map for a section."""
    map_path = _get_section_map_path(section_id)
    if not map_path.exists():
        return []
    with open(map_path, encoding="utf-8") as f:
        return json.load(f)


def _save_section_student_map(section_id: str, smap: list[dict]) -> None:
    """Save student map for a section."""
    _ensure_section_dir()
    map_path = _get_section_map_path(section_id)
    tmp_path = map_path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(smap, f, indent=2, ensure_ascii=False)
    os.replace(str(tmp_path), str(map_path))


# Quoted so the annotation does not resolve the lazy faiss proxy at def time.
def _save_section_faiss_index(section_id: str, index: "faiss.Index") -> None:
    """Save FAISS index for a section."""
    _ensure_section_dir()
    index_path = _get_section_index_path(section_id)
    tmp_path = str(index_path) + ".tmp"
    faiss.write_index(index, tmp_path)
    os.replace(tmp_path, str(index_path))


def add_to_section_faiss(
    section_id: str, student_id: str, student_name: str, embedding: np.ndarray
) -> bool:
    """
    Add a student embedding to a section-specific FAISS index.

    Args:
        section_id: Section identifier (e.g., "CSE-A", "BIOTECH-B")
        student_id: Student registration number
        student_name: Student display name
        embedding: 512-dim float32 L2-normalized vector

    Returns:
        True if successful, False otherwise
    """
    with _faiss_lock:
        try:
            index_path = _get_section_index_path(section_id)

            # Load or create section index
            if index_path.exists():
                index = faiss.read_index(str(index_path))
            else:
                index = faiss.IndexFlatIP(512)

            # Load student map
            smap = _load_section_student_map(section_id)

            # Add embedding to flat index
            vec = embedding.astype(np.float32).reshape(1, 512)
            faiss.normalize_L2(vec)
            index.add(vec)

            # Append to student map
            smap.append(
                {
                    "id": student_id,
                    "name": student_name,
                }
            )

            # Save updates
            _save_section_faiss_index(section_id, index)
            _save_section_student_map(section_id, smap)

            logger.info(
                "Section FAISS: added %s to section %s at position %d (total: %d)",
                student_id,
                section_id,
                index.ntotal - 1,
                index.ntotal,
            )
            return True

        except Exception as e:
            logger.error(
                "Failed to add to section FAISS for %s in section %s: %s",
                student_id,
                section_id,
                e,
            )
            return False


def search_in_section(
    section_id: str, embedding: np.ndarray, top_k: int = 5
) -> list[dict]:
    """
    Search for a student in a section-specific FAISS index.

    If no section-specific index exists yet, falls back to searching the master
    FAISS index (``data/faiss_index.bin``) and post-filtering results to students
    that belong to ``section_id``.  This ensures the endpoint works even before
    per-section indices have been generated via ``build_section_index_from_master``.

    Args:
        section_id: Section identifier (e.g. "AIML-3-D")
        embedding: 512-dim float32 L2-normalised query vector
        top_k: Number of results to return

    Returns:
        List of {student_id, student_name, distance, rank} dicts
    """
    with _faiss_lock:
        try:
            index_path = _get_section_index_path(section_id)
            if not index_path.exists():
                logger.info(
                    "Section index for '%s' not found — using master-index fallback",
                    section_id,
                )
                # Release the lock before calling fallback (which re-acquires it)
            else:
                index = faiss.read_index(str(index_path))
                smap = _load_section_student_map(section_id)

                vec = embedding.astype(np.float32).reshape(1, 512)
                faiss.normalize_L2(vec)
                distances, indices = index.search(vec, min(top_k, max(index.ntotal, 1)))

                results = []
                for i in range(len(indices[0])):
                    idx = int(indices[0][i])
                    if idx < len(smap):
                        results.append(
                            {
                                "student_id": smap[idx]["id"],
                                "student_name": smap[idx]["name"],
                                "distance": float(distances[0][i]),
                                "rank": i + 1,
                            }
                        )
                return results

        except Exception as e:
            logger.error("Failed to search section FAISS for %s: %s", section_id, e)

    # Fallback: master index search with section post-filter (runs outside lock)
    return _search_master_with_section_filter(section_id, embedding, top_k)


def get_section_student_count(section_id: str) -> int:
    """
    Get number of students enrolled in a section.
    Uses section-specific map if it exists, otherwise counts from master student_map.
    """
    with _faiss_lock:
        try:
            smap = _load_section_student_map(section_id)
            if smap:
                return len(smap)
        except Exception:
            pass

    # Fallback: count from master map
    dept, year, sec = _parse_section_id(section_id)
    master_smap = _load_master_map()
    count = 0
    for student in master_smap:
        s_dept = student.get("branch") or student.get("department", "")
        s_year_raw = student.get("year")
        s_year = int(s_year_raw) if s_year_raw is not None else None
        s_sec = student.get("section", "")
        if s_dept == dept and (year is None or s_year == year) and s_sec == sec:
            count += 1
    return count


def get_section_student_names(section_id: str) -> list[str]:
    """Get all student names in a section."""
    with _faiss_lock:
        try:
            smap = _load_section_student_map(section_id)
            return [s["name"] for s in smap]
        except Exception:
            return []


# ── Master-index helpers (fallback when section-specific index missing) ───────

MASTER_INDEX_PATH = DATA_DIR / "faiss_index.bin"
MASTER_MAP_PATH = DATA_DIR / "student_map.json"


def _parse_section_id(section_id: str) -> tuple:
    """Parse 'AIML-3-D' → ('AIML', 3, 'D'), 'CSE-A' → ('CSE', None, 'A')."""
    parts = section_id.split("-")
    if len(parts) >= 3:
        dept = parts[0]
        year = int(parts[1]) if parts[1].isdigit() else None
        sec = "-".join(parts[2:])
    else:
        dept = parts[0]
        year = None
        sec = parts[1] if len(parts) > 1 else None
    return dept, year, sec


def _get_master_paths() -> tuple[Path, Path]:
    """Resolve active master index and student map paths with bundle fallback."""
    master_index = DATA_DIR / "faiss_index.bin"
    master_map = DATA_DIR / "student_map.json"
    if master_index.exists() and master_index.stat().st_size > 1000 and master_map.exists():
        return master_index, master_map
    
    # Fallback to compiled bundle
    bundle_dir = _root_dir / "smartclass_enrollment_augmentation" / "output" / "master_faiss_bundle"
    b_index = bundle_dir / "faiss_index.bin"
    b_map = bundle_dir / "student_map.json"
    if b_index.exists() and b_map.exists():
        return b_index, b_map
    return master_index, master_map


def _load_master_map() -> list[dict]:
    """Load master student_map.json and return as a plain list."""
    _, map_path = _get_master_paths()
    if not map_path.exists():
        return []
    with open(map_path, encoding="utf-8") as f:
        raw = json.load(f)
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        schema = int(raw.get("schema_version", 0))
        if schema >= 1:
            return raw.get("students", [])
        # Legacy int-keyed dict
        try:
            return [v for _, v in sorted(raw.items(), key=lambda x: int(x[0]))]
        except (ValueError, TypeError):
            return []
    return []


def _build_master_vector_owners(smap: list[dict], ntotal: int) -> list[dict | None]:
    """Map every master FAISS vector position to the student who owns it.

    This mapping is NOT the identity. Enrolment writes one vector per sub-centre
    — three per student in the current bundle — so the master index holds 1011
    vectors for 337 students. Treating a FAISS id as a position in the student
    list, which is what the section-filtered search used to do, is wrong in two
    separate ways at once:

      * ids 0,1,2 are all the FIRST student's sub-centres, but a positional read
        returns students 0, 1 and 2 — so two of every three hits name the wrong
        person, with full confidence;
      * every id >= len(smap) — 674 of 1011 positions, two thirds of the index —
        falls off the end of the list and is silently skipped, so most of the
        enrolled population is unfindable.

    `build_section_index_from_master` already solved this for section indices by
    writing one map entry per vector. This is the same fix for the master index,
    done as a lookup instead of a rebuild so the bundle on disk is untouched.

    Returns a list of length `ntotal` where each slot is the owning student
    record, or None for a position no student claims.
    """
    owners: list[dict | None] = [None] * ntotal
    for list_pos, student in enumerate(smap):
        raw = student.get("embedding_indices")
        if raw and isinstance(raw, list):
            positions = [int(x) for x in raw]
        else:
            # Pre-sub-centre bundles stored a single vector per student. Fall
            # back to embedding_idx, and only then to list position.
            positions = [int(student.get("embedding_idx", list_pos))]
        for pos in positions:
            if 0 <= pos < ntotal:
                owners[pos] = student
    return owners


def search_master_faiss(embedding: np.ndarray, top_k: int = 5) -> list[dict]:
    """Search the GLOBAL master index and return the true identity of a face.

    This is the identity-resolution primitive for section attendance. Searching
    a section-scoped index cannot answer "who is this?" — it can only answer
    "which member of this section is nearest?", and for a face that belongs to
    no member it still returns one. The caller must know the real identity
    before it can decide whether that person belongs in the room.

    Sub-centres are collapsed per student, keeping the best-scoring one: three
    vectors of the same face are one identity, not three candidates, and without
    collapsing them a single student would fill the whole top-k.

    Returns [{student_id, student_name, department, year, section, distance,
    rank}] ordered by descending cosine similarity. `distance` is an inner
    product on L2-normalised vectors, i.e. cosine similarity in [-1, 1] — higher
    is better, matching what `search_in_section` returns.
    """
    index_path, _ = _get_master_paths()
    if not index_path.exists():
        logger.warning("Master FAISS index not found at %s", index_path)
        return []

    smap = _load_master_map()
    if not smap:
        logger.warning("Master student map is empty or missing")
        return []

    with _faiss_lock:
        try:
            master_idx = faiss.read_index(str(index_path))
            owners = _build_master_vector_owners(smap, master_idx.ntotal)

            vec = embedding.astype(np.float32).reshape(1, 512)
            faiss.normalize_L2(vec)

            # Over-fetch: with up to 3 sub-centres per student the top-k raw
            # vectors can collapse to as few as ceil(k/3) distinct people.
            search_k = int(min(master_idx.ntotal, max(top_k * 6, 30)))
            distances, indices = master_idx.search(vec, search_k)

            best: dict[str, dict] = {}
            for rank_pos in range(len(indices[0])):
                pos = int(indices[0][rank_pos])
                if pos < 0:
                    continue  # FAISS pads with -1 when fewer than k results
                student = owners[pos] if pos < len(owners) else None
                if student is None:
                    continue
                sid = student.get("id") or student.get("student_id", "")
                if not sid:
                    continue
                score = float(distances[0][rank_pos])
                current = best.get(sid)
                if current is not None and current["distance"] >= score:
                    continue
                year_raw = student.get("year")
                best[sid] = {
                    "student_id": sid,
                    "student_name": student.get("name", ""),
                    "department": student.get("branch")
                    or student.get("department", ""),
                    "year": int(year_raw) if year_raw is not None else None,
                    "section": student.get("section", ""),
                    "distance": score,
                }

            ranked = sorted(best.values(), key=lambda r: r["distance"], reverse=True)
            for i, r in enumerate(ranked):
                r["rank"] = i + 1
            return ranked[:top_k]

        except Exception as e:
            logger.error("Master FAISS search failed: %s", e)
            return []


def _search_master_with_section_filter(
    section_id: str, embedding: np.ndarray, top_k: int = 5
) -> list[dict]:
    """
    Search master FAISS index and post-filter results to students in ``section_id``.

    Kept for callers that want a section-restricted answer from the master index
    (notably `search_in_section`'s fallback when a section index has not been
    built yet). It now delegates identity resolution to `search_master_faiss`
    rather than repeating the vector-position lookup, which mapped FAISS ids
    straight into the student list and therefore named the wrong student for two
    of every three sub-centres while dropping every position past the end of the
    list. See `_build_master_vector_owners` for the full description.

    NOTE for attendance callers: a section filter applied to search results is
    NOT a section authorisation check. Filtering discards the true top match and
    returns the best *remaining* member of the section, so an outsider's face
    still comes back as some enrolled member of the room. Use
    `search_master_faiss` and check membership on the resolved identity.
    """
    dept, year, sec = _parse_section_id(section_id)

    # Over-fetch generously: the wanted section is a small slice of the cohort,
    # so a section member may sit well below the global top-k.
    candidates = search_master_faiss(embedding, top_k=max(top_k * 8, 60))

    results = []
    for cand in candidates:
        dept_ok = dept == cand["department"]
        year_ok = year is None or year == cand["year"]
        sec_ok = sec == cand["section"]
        if dept_ok and year_ok and sec_ok:
            results.append(
                {
                    "student_id": cand["student_id"],
                    "student_name": cand["student_name"],
                    "distance": cand["distance"],
                    "rank": len(results) + 1,
                }
            )
            if len(results) >= top_k:
                break

    logger.info(
        "Master-index fallback for section '%s': %d candidates, %d section matches",
        section_id,
        len(candidates),
        len(results),
    )
    return results


def build_section_index_from_master(section_id: str) -> dict:
    """
    Build (or rebuild) a section-specific FAISS index from the master index.
    """
    dept, year, sec = _parse_section_id(section_id)
    index_path, _ = _get_master_paths()

    if not index_path.exists():
        return {
            "section_id": section_id,
            "students_added": 0,
            "success": False,
            "error": "Master FAISS index not found",
        }

    smap = _load_master_map()
    if not smap:
        return {
            "section_id": section_id,
            "students_added": 0,
            "success": False,
            "error": "Master student map empty or missing",
        }

    with _faiss_lock:
        try:
            master_idx = faiss.read_index(str(index_path))

            new_index = faiss.IndexFlatIP(512)
            new_smap: list[dict] = []

            for list_pos, student in enumerate(smap):
                s_dept = student.get("branch") or student.get("department", "")
                s_year_raw = student.get("year")
                s_year = int(s_year_raw) if s_year_raw is not None else None
                s_sec = student.get("section", "")

                if s_dept != dept:
                    continue
                if year is not None and s_year != year:
                    continue
                if s_sec != sec:
                    continue

                # Reconstruct vector(s) from master index (handles sub-center lists)
                embedding_indices = student.get("embedding_indices")
                if embedding_indices and isinstance(embedding_indices, list):
                    indices_to_add = [int(x) for x in embedding_indices]
                else:
                    indices_to_add = [int(student.get("embedding_idx", list_pos))]

                # CRITICAL: append one map entry per VECTOR added, so the section
                # map stays 1:1 aligned with FAISS positions. Students have up to 3
                # sub-centres; adding N vectors but one map entry per student made
                # search() map a vector position to the wrong student (smap[idx]
                # treats a vector index as a student index) and silently drop every
                # match at position >= len(map). Keeping all sub-centres improves
                # recall; the per-vector map keeps identities correct.
                student_entry = {
                    "id": student.get("id") or student.get("student_id", ""),
                    "name": student.get("name", ""),
                }
                for faiss_pos in indices_to_add:
                    if faiss_pos >= master_idx.ntotal:
                        continue
                    vec = np.zeros((1, 512), dtype=np.float32)
                    master_idx.reconstruct(faiss_pos, vec[0])
                    faiss.normalize_L2(vec)
                    new_index.add(vec)
                    new_smap.append(student_entry)

            # Persist
            _ensure_section_dir()
            _save_section_faiss_index(section_id, new_index)
            _save_section_student_map(section_id, new_smap)

            logger.info(
                "Built section index for '%s': %d students from master of %d",
                section_id,
                len(new_smap),
                len(smap),
            )
            return {
                "section_id": section_id,
                "students_added": len(new_smap),
                "success": True,
            }

        except Exception as e:
            logger.error(
                "build_section_index_from_master failed for %s: %s", section_id, e
            )
            return {
                "section_id": section_id,
                "students_added": 0,
                "success": False,
                "error": str(e),
            }


def section_exists(section_id: str) -> bool:
    """Check if a section index exists."""
    return _get_section_index_path(section_id).exists()


def delete_section_index(section_id: str) -> bool:
    """Delete a section index and its student map."""
    with _faiss_lock:
        try:
            index_path = _get_section_index_path(section_id)
            map_path = _get_section_map_path(section_id)

            if index_path.exists():
                os.remove(index_path)
            if map_path.exists():
                os.remove(map_path)

            logger.info("Deleted section index for %s", section_id)
            return True
        except Exception as e:
            logger.error("Failed to delete section index for %s: %s", section_id, e)
            return False


# ── Q-1 fix: Redis pub/sub subscriber ─────────────────────────────────────────


def subscribe_to_faiss_updates(redis_url: str) -> None:
    """
    Q-1 fix: Start a background daemon thread that subscribes to the 'faiss_update'
    Redis pub/sub channel published by enrollment.py after every successful enrollment.

    Root cause (RC-4): Three FAISS stacks (master, section-scoped, edge) were updated
    independently. The master was updated immediately by enrollment, but the section-scoped
    stack had no invalidation trigger — it only updated when explicitly requested via API.
    This function bridges that gap by rebuilding affected section indices immediately.

    Usage in main.py lifespan:
        from app.services.faiss.section_faiss import subscribe_to_faiss_updates
        subscribe_to_faiss_updates(settings.redis_url)
    """
    global _subscriber_thread

    with _subscriber_lock:
        if _subscriber_thread is not None and _subscriber_thread.is_alive():
            logger.debug(
                "section_faiss subscriber already running — skipping duplicate start"
            )
            return

        def _loop() -> None:
            try:
                import redis as _redis
            except ImportError:
                logger.warning(
                    "redis-py not installed — section_faiss subscriber disabled. "
                    "Section indices will only update on explicit API call."
                )
                return

            backoff = 5.0
            max_backoff = 120.0

            while True:
                try:
                    client = _redis.Redis.from_url(
                        redis_url,
                        decode_responses=True,
                        socket_connect_timeout=5,
                    )
                    pubsub = client.pubsub()
                    pubsub.subscribe(_FAISS_UPDATE_CHANNEL)
                    logger.info(
                        "section_faiss: subscribed to '%s' channel",
                        _FAISS_UPDATE_CHANNEL,
                    )
                    backoff = 5.0  # reset on successful connect

                    for message in pubsub.listen():
                        if message["type"] != "message":
                            continue

                        section_id: str | None = None
                        try:
                            payload = json.loads(message["data"])
                            section_id = payload.get("section_id") or payload.get(
                                "section"
                            )
                            student_id = payload.get("student_id", "?")
                            logger.info(
                                "section_faiss: received faiss_update for student=%s section=%s",
                                student_id,
                                section_id,
                            )
                        except Exception:
                            logger.debug(
                                "section_faiss: non-JSON pub/sub message — rebuilding all known sections"
                            )

                        if section_id:
                            # Rebuild only the affected section
                            result = build_section_index_from_master(section_id)
                            if result["success"]:
                                logger.info(
                                    "section_faiss: rebuilt '%s' index — %d students",
                                    section_id,
                                    result["students_added"],
                                )
                            else:
                                logger.warning(
                                    "section_faiss: rebuild of '%s' failed: %s",
                                    section_id,
                                    result.get("error", "unknown"),
                                )
                        else:
                            # No section_id in payload — rebuild all known sections
                            existing = list(
                                SECTION_INDEX_DIR.glob("section_*_index.bin")
                            )
                            for idx_path in existing:
                                # Extract section_id from filename: section_<id>_index.bin
                                name = idx_path.stem  # "section_AIML-3-D_index"
                                if name.startswith("section_") and name.endswith(
                                    "_index"
                                ):
                                    sid = name[len("section_") : -len("_index")]
                                    build_section_index_from_master(sid)

                except Exception as exc:
                    logger.warning(
                        "section_faiss subscriber error (%s) — retrying in %.0fs",
                        exc,
                        backoff,
                    )
                    import time

                    time.sleep(backoff)
                    backoff = min(backoff * 2, max_backoff)

        _subscriber_thread = threading.Thread(
            target=_loop,
            daemon=True,
            name="section-faiss-subscriber",
        )
        _subscriber_thread.start()
        logger.info("section_faiss: Redis subscriber thread started")
