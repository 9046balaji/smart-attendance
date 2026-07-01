#!/usr/bin/env python
"""
test_group_attendance.py — Standalone Group Photo Attendance Test
SmartClass Attendance v2.0

Tests the full recognition pipeline on static group photos:
  SCRFD detection → 5-point alignment → MobileFaceNet embedding → FAISS search

Section filter: only students belonging to the configured SECTION_FILTER
(default: AIML branch, Section D) are counted as recognised and marked
present.  Faces in the photo belonging to other sections are still detected
and annotated visually but are EXCLUDED from the attendance roster and API
calls — matching the behaviour of the frontend scanner when opened for a
specific section.

Usage:
    python test_group_attendance.py
    python test_group_attendance.py --api-url http://localhost:8000 --token <JWT>
"""

import argparse
import glob
import json
import logging
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import scipy.optimize

try:
    import requests as _requests

    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False

# Ensure src is on path
SRC_DIR = os.path.join(os.path.dirname(__file__), "src")
sys.path.insert(0, SRC_DIR)

from src.vision.detector import SCRFDDetector
from src.vision.alignment import align_face
from src.vision.enhancement import enhance_face
from src.vision.faiss_search import FAISSIndex
from smartclass_enrollment_augmentation.pipeline.identity_validator import FaceNetBackend

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("test_group_attendance")

# ── Configuration ─────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
CONFIG = {
    "detector_model": str(BASE_DIR / "models" / "det_500m.onnx"),
    "recognizer_model": str(BASE_DIR / "models" / "w600k_mbf.onnx"),
    "faiss_index": str(BASE_DIR / "smartclass_enrollment_augmentation" / "faiss_bundle_local" / "faiss_index.bin"),
    "student_map": str(BASE_DIR / "smartclass_enrollment_augmentation" / "faiss_bundle_local" / "student_map.json"),
    "photos_dir": str(BASE_DIR / "photos testing"),
    "output_dir": str(BASE_DIR / "test_output"),
    "conf_threshold": 0.45,
    "nms_threshold": 0.4,
    "cosine_threshold": 0.45,  # RC-3 fix: raised from 0.22 to production-grade threshold
    "multi_scale": True,
    "scales": [
        0.75,
        1.0,
        1.5,
    ],  # RC-1 fix: removed 2.0x which caused Lanczos ringing artifacts
    "tile_size": 640,
    "tile_overlap": 0.2,
    "upscale_factor": 1.0,  # RC-1 fix: detect at original resolution — no full-frame upscale
    # ── Section filter ─────────────────────────────────────────────────────
    # Only students matching BOTH branch AND section below will be included
    # in the attendance roster and API marking calls, even if faces from
    # other sections appear in the same photo.  This mirrors the behaviour
    # of the frontend attendance scanner when opened for a specific section.
    "section_filter": {},
    # section_id used when calling the backend REST API
    "api_section_id": "CSE-3-A",
}

# ── Colors for annotation ────────────────────────────────────────────────────
GREEN = (0, 200, 0)  # Section-D match
YELLOW = (0, 220, 255)  # Recognised but NOT in target section
RED = (0, 0, 255)  # Unknown / below threshold
WHITE = (255, 255, 255)


# ── Section whitelist ─────────────────────────────────────────────────────────


def build_section_whitelist(student_map_path: str) -> set[str]:
    """
    Return a set of student IDs that belong to the configured section.

    Even if faces from other sections are detected in the photo, only IDs
    present in this whitelist are included in the attendance roster and the
    API marking calls.  This mirrors the frontend scanner: opening the scanner
    for AIML-3-D means attendance is recorded ONLY for AIML Section-D students.
    """
    sf = CONFIG.get("section_filter", {})
    target_branch = sf.get("branch", "").upper()
    target_section = sf.get("section", "").upper()

    if not target_branch and not target_section:
        logger.info("[FILTER] No section filter configured — all students eligible.")
        return set()  # empty = no filtering

    with open(student_map_path, encoding="utf-8") as fh:
        data = json.load(fh)

    whitelist: set[str] = set()
    for s in data.get("students", []):
        branch = str(s.get("branch", "")).upper()
        section = str(s.get("section", "")).upper()
        if (not target_branch or branch == target_branch) and (
            not target_section or section == target_section
        ):
            whitelist.add(s["id"])

    logger.info(
        "[FILTER] Section filter → branch=%s section=%s  |  %d enrolled students whitelisted",
        target_branch or "ANY",
        target_section or "ANY",
        len(whitelist),
    )
    return whitelist


def is_in_section(student_id: str, whitelist: set[str]) -> bool:
    """Return True when the student_id is in the target section (or no filter set)."""
    if not whitelist:
        return True  # no filter → all pass
    return student_id in whitelist


# ── API attendance marking ────────────────────────────────────────────────────


def mark_attendance_via_api(
    student_id: str,
    student_name: str,
    confidence: float,
    api_url: str,
    token: str,
    session_id: str | None = None,
) -> bool:
    """
    POST to the backend REST API to mark a Section-D student present.

    Only called for students that pass the section whitelist filter.
    Returns True on success, False on any failure.
    """
    if not _HAS_REQUESTS:
        logger.warning("[API] 'requests' library not available — skipping API marking.")
        return False

    section_id = CONFIG.get("api_section_id", "AIML-3-D")
    url = f"{api_url}/api/v1/sections/{section_id}/attendance/mark"
    payload = {
        "student_id": student_id,
        "confidence": confidence,
    }
    if session_id:
        payload["session_id"] = session_id

    try:
        resp = _requests.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        if resp.status_code == 200:
            logger.info(
                "[API] ✓ Marked present: %-25s (ID: %s, conf: %.3f)",
                student_name,
                student_id,
                confidence,
            )
            return True
        else:
            logger.warning(
                "[API] ✗ Failed for %s: HTTP %d — %s",
                student_id,
                resp.status_code,
                resp.text[:200],
            )
            return False
    except Exception as exc:
        logger.error("[API] Request error for %s: %s", student_id, exc)
        return False


def load_pipeline():
    """Initialize all pipeline components."""
    # Initialize models
    logger.info("Initializing models...")
    sess_opts = {
        "intra_op_num_threads": 4,
        "inter_op_num_threads": 1,
        "graph_optimization_level": "ORT_ENABLE_ALL",
        "enable_mem_pattern": True,
        "enable_cpu_mem_arena": True,
        "providers": ["CUDAExecutionProvider", "CPUExecutionProvider"],
    }
    detector = SCRFDDetector(
        model_path=CONFIG["detector_model"],
        session_options=sess_opts,
    )

    logger.info("Using FaceNetBackend to match enrollment pipeline...")
    recognizer = FaceNetBackend(use_gpu=True)

    logger.info("Loading FAISS index...")
    faiss_index = FAISSIndex(
        CONFIG["faiss_index"],
        CONFIG["student_map"],
        cosine_threshold=CONFIG["cosine_threshold"],
    )
    logger.info("✓ FAISS loaded: %d enrolled vectors", faiss_index.total_enrolled)

    return detector, recognizer, faiss_index


def detect_faces(detector, image):
    """Run face detection (multi-scale if configured)."""
    if CONFIG["multi_scale"]:
        faces = detector.detect_multiscale(
            image,
            conf_threshold=CONFIG["conf_threshold"],
            nms_threshold=CONFIG["nms_threshold"],
            scales=CONFIG["scales"],
            tile_size=CONFIG["tile_size"],
            tile_overlap=CONFIG["tile_overlap"],
        )
    else:
        faces = detector.detect(
            image,
            conf_threshold=CONFIG["conf_threshold"],
            nms_threshold=CONFIG["nms_threshold"],
        )
    return faces


def process_photo(
    detector, recognizer, faiss_index, image_path, section_whitelist: set | None = None
):
    """Process a single group photo through the full pipeline.

    Args:
        section_whitelist: Set of student IDs for the target section.
            Faces recognized as students NOT in this set are annotated
            YELLOW and excluded from the returned ``students`` list.
            If None/empty, all recognised students are included (no filter).
    """
    image = cv2.imread(image_path)
    if image is None:
        logger.error("Could not load image: %s", image_path)
        return None

    h, w = image.shape[:2]
    fname = os.path.basename(image_path)
    logger.info("─" * 60)
    logger.info("Processing: %s (%dx%d)", fname, w, h)

    # Upscale entire image to feed more pixels into the affine warp
    scale_f = CONFIG.get("upscale_factor", 2.0)
    if scale_f != 1.0:
        logger.info(
            "  [UPSIZE] Upscaling image %.1fx for better crop resolution...", scale_f
        )
        proc_image = cv2.resize(
            image,
            (int(w * scale_f), int(h * scale_f)),
            interpolation=cv2.INTER_LANCZOS4,
        )
    else:
        proc_image = image

    # Step 1: Detection
    t0 = time.time()
    faces = detect_faces(detector, proc_image)
    det_ms = (time.time() - t0) * 1000
    logger.info("  [DETECT] Found %d faces in %.1f ms", len(faces), det_ms)

    if not faces:
        return {
            "file": fname,
            "dimensions": f"{w}x{h}",
            "faces_detected": 0,
            "faces_recognized": 0,
            "students": [],
            "detection_ms": det_ms,
            "recognition_ms": 0,
        }

    # Step 2: Alignment + Enhancement + TTA Embedding Extraction
    t1 = time.time()
    embeddings_list = []
    valid_face_indices = []

    # AI Super-Resolution Backend Initialization
    use_sr = False
    try:
        sr = cv2.dnn_superres.DnnSuperResImpl_create()
        sr.readModel("models/FSRCNN_x3.pb")
        sr.setModel("fsrcnn", 3)
        use_sr = True
        logger.info("  [AI-ENHANCE] FSRCNN Deep Super-Resolution initialized.")
    except Exception as e:
        logger.warning(
            "  [AI-ENHANCE] FSRCNN failed to load, falling back to Lanczos: %s", e
        )

    for i, face in enumerate(faces):
        try:
            # 1. Align from UPSCALED image
            aligned = align_face(proc_image, face)

            # 1.5 AI FSRCNN: per-crop SR gate — only upscale faces that are too small (< 64px wide)
            face_w = int(face.bbox[2] - face.bbox[0])
            if use_sr and face_w < 64:
                try:
                    aligned = sr.upsample(aligned)
                    aligned = cv2.resize(
                        aligned, (112, 112), interpolation=cv2.INTER_LANCZOS4
                    )
                except Exception as sr_e:
                    logger.debug("   FSRCNN skipped for crop: %s", sr_e)

            # 2. Face Enhancement
            # SKIP enhancement because enrollment pipeline did not use it.
            enhanced = aligned

            # 3. Test-Time Augmentation (Original + Flipped)
            # SKIP TTA because enrollment did not use it and MobileFaceNet is sensitive to flip.
            emb = recognizer.get_embedding(enhanced)
            
            embeddings_list.append(emb.astype(np.float32))
            valid_face_indices.append(i)
        except Exception as e:
            logger.warning("  Alignment/Embedding failed for face %d: %s", i, e)

    if not embeddings_list:
        return {
            "file": fname,
            "dimensions": f"{w}x{h}",
            "faces_detected": len(faces),
            "faces_recognized": 0,
            "students": [],
            "detection_ms": det_ms,
            "recognition_ms": 0,
        }

    # Stack custom TTA embeddings
    embeddings = np.vstack(embeddings_list)
    embed_ms = (time.time() - t1) * 1000

    # Step 4: Global Bipartite Mapping (Hungarian Algorithm)
    t2 = time.time()
    recognized_students = []
    seen_ids = set()
    other_section_count = 0
    annotated = image.copy()

    total_enrolled = faiss_index.total_enrolled  # 984 (= 328 students × 3 sub-centers)
    if total_enrolled > 0:
        # Extract entire FAISS sub-center universe (984 × 512)
        enrolled_embeddings = np.zeros((total_enrolled, 512), dtype=np.float32)
        for i in range(total_enrolled):
            enrolled_embeddings[i] = faiss_index.index.reconstruct(i)

        # Compute raw similarity matrix (N_faces × 984)
        raw_sim = embeddings @ enrolled_embeddings.T  # (F × 984)

        # --- V2 Sub-Center Collapse ---
        # Build unique student list from the slot→student map
        slot_to_sid = faiss_index.student_ids  # length 984, 3 slots per student
        unique_sids = list(dict.fromkeys(slot_to_sid))  # preserve order, deduplicate
        n_students = len(unique_sids)
        sid_to_col = {sid: col for col, sid in enumerate(unique_sids)}

        # Collapse: for each face, take max similarity across all sub-centers of each student
        collapsed_sim = np.full((len(embeddings), n_students), -1.0, dtype=np.float32)
        for slot_idx, slot_sid in enumerate(slot_to_sid):
            col = sid_to_col[slot_sid]
            # max-pool: keep highest sub-center similarity per student
            collapsed_sim[:, col] = np.maximum(collapsed_sim[:, col], raw_sim[:, slot_idx])

        # Scipy Hungarian Algorithm on the collapsed (N_faces × N_students) matrix
        cost_matrix = 1.0 - collapsed_sim
        face_inds, student_inds = scipy.optimize.linear_sum_assignment(cost_matrix)

        # Determine dynamically unmapped faces
        assigned_faces = set(face_inds)

        # Process mathematically perfect non-overlapping assignment mapping
        for r in range(len(face_inds)):
            face_idx = face_inds[r]
            stud_idx = student_inds[r]
            sim = float(collapsed_sim[face_idx, stud_idx])

            orig_idx = valid_face_indices[face_idx]
            bbox = faces[orig_idx].bbox.astype(int)

            sid = unique_sids[stud_idx] if stud_idx < n_students else "UNKNOWN"
            name = faiss_index.get_student_name(sid) or sid

            # Margin guard against collapsed matrix (now correctly measures
            # the gap between top-1 student and top-2 different student)
            _MARGIN_MIN = 0.02
            if collapsed_sim.shape[1] >= 2:
                _row = collapsed_sim[face_idx]
                _top2 = np.partition(_row, -2)[-2:]
                _margin = float(_top2[1]) - float(_top2[0])
            else:
                _margin = 1.0

            if sim >= CONFIG["cosine_threshold"] and _margin >= _MARGIN_MIN:
                in_section = is_in_section(sid, section_whitelist)
                if in_section:
                    logger.info(
                        "      Face %d (bbox %s) SECTION MATCH: %s (sim: %.3f margin: %.3f)",
                        orig_idx,
                        list(bbox),
                        name,
                        sim,
                        _margin,
                    )
                    color = GREEN
                    label = f"{name} ({sim:.2f})"
                    if sid not in seen_ids:
                        seen_ids.add(sid)
                        recognized_students.append(
                            {
                                "student_id": sid,
                                "name": name,
                                "similarity": round(sim, 4),
                                "confidence": round((sim + 1.0) / 2.0, 4),
                            }
                        )
                else:
                    logger.info(
                        "      Face %d (bbox %s) OTHER SECTION: %s (sim: %.3f) — skipped",
                        orig_idx,
                        list(bbox),
                        name,
                        sim,
                    )
                    color = YELLOW
                    label = f"~{name} [other sec]"
                    other_section_count += 1
            else:
                logger.info(
                    "      Face %d (bbox %s) match rejected: %s (sim: %.3f margin: %.3f)",
                    orig_idx,
                    list(bbox),
                    name,
                    sim,
                    _margin,
                )
                color = RED
                label = "Unknown"

            # Draw bbox
            bbox_orig = bbox.copy()
            if scale_f != 1.0:
                bbox_orig = (bbox / scale_f).astype(int)

            cv2.rectangle(
                annotated,
                (bbox_orig[0], bbox_orig[1]),
                (bbox_orig[2], bbox_orig[3]),
                color,
                2,
            )
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(
                annotated,
                (bbox_orig[0], bbox_orig[1] - th - 8),
                (bbox_orig[0] + tw + 4, bbox_orig[1]),
                color,
                -1,
            )
            cv2.putText(
                annotated,
                label,
                (bbox_orig[0] + 2, bbox_orig[1] - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                WHITE,
                1,
                cv2.LINE_AA,
            )

        # Process leftover unassigned faces
        unassigned_faces = set(range(len(embeddings))) - assigned_faces
        for face_idx in unassigned_faces:
            orig_idx = valid_face_indices[face_idx]
            bbox = faces[orig_idx].bbox.astype(int)
            logger.info(
                "      Face %d (bbox %s) has NO candidates matrix mapping",
                orig_idx,
                list(bbox),
            )
            bbox_orig = bbox.copy()
            if scale_f != 1.0:
                bbox_orig = (bbox / scale_f).astype(int)
            cv2.rectangle(
                annotated,
                (bbox_orig[0], bbox_orig[1]),
                (bbox_orig[2], bbox_orig[3]),
                RED,
                2,
            )
            label = "Unknown"
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(
                annotated,
                (bbox_orig[0], bbox_orig[1] - th - 8),
                (bbox_orig[0] + tw + 4, bbox_orig[1]),
                RED,
                -1,
            )
            cv2.putText(
                annotated,
                label,
                (bbox_orig[0] + 2, bbox_orig[1] - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                WHITE,
                1,
                cv2.LINE_AA,
            )

    search_ms = (time.time() - t2) * 1000
    total_recog_ms = embed_ms + search_ms
    logger.info("  [EMBED]  %d embeddings in %.1f ms", len(embeddings), embed_ms)
    logger.info("  [SEARCH] Global Bipartite matrix optimized in %.1f ms", search_ms)

    # Save annotated image
    os.makedirs(CONFIG["output_dir"], exist_ok=True)
    out_path = os.path.join(CONFIG["output_dir"], f"annotated_{fname}")
    cv2.imwrite(out_path, annotated)
    logger.info("  [SAVE]   Annotated → %s", out_path)

    # Log recognized students
    logger.info("  [RESULT] %d unique students matched:", len(recognized_students))
    for s in recognized_students:
        marker = "✓" if s["similarity"] >= 0.65 else "~"
        logger.info(
            "    %s %-25s (ID: %s, sim: %.4f)",
            marker,
            s["name"],
            s["student_id"],
            s["similarity"],
        )

    in_section_count = len(recognized_students)
    logger.info(
        "  [SECTION] %d in target section, %d filtered (other section)",
        in_section_count,
        other_section_count,
    )

    return {
        "file": fname,
        "dimensions": f"{w}x{h}",
        "faces_detected": len(faces),
        "faces_aligned": len(embeddings_list),
        "faces_recognized": in_section_count,
        "faces_other_section": other_section_count,
        "students": recognized_students,
        "detection_ms": round(det_ms, 1),
        "recognition_ms": round(total_recog_ms, 1),
        "annotated_path": out_path,
    }


def main():
    # ── CLI arguments ────────────────────────────────────────────────────────
    parser = argparse.ArgumentParser(
        description="SmartClass group photo attendance tester"
    )
    parser.add_argument(
        "--api-url", default=None, help="Backend base URL, e.g. http://localhost:8000"
    )
    parser.add_argument(
        "--token",
        default=None,
        help="JWT Bearer token for attendance marking API calls",
    )
    parser.add_argument(
        "--session-id",
        default=None,
        help="Active session ID to mark attendance against",
    )
    parser.add_argument(
        "--photos-dir",
        default=None,
        help="Override photos directory (default from CONFIG)",
    )
    args = parser.parse_args()

    if args.photos_dir:
        CONFIG["photos_dir"] = args.photos_dir

    # ── Load pipeline ────────────────────────────────────────────────────────
    detector, recognizer, faiss_index = load_pipeline()

    # ── Build AIML Section-D whitelist ───────────────────────────────────────
    section_whitelist = build_section_whitelist(CONFIG["student_map"])
    sf = CONFIG.get("section_filter", {})
    filter_label = (
        f"{sf.get('branch','?')} Section {sf.get('section','?')}"
        if sf
        else "(no filter)"
    )

    # Find test photos
    photo_dir = CONFIG["photos_dir"]
    photos = sorted(
        glob.glob(os.path.join(photo_dir, "*.jpeg"))
        + glob.glob(os.path.join(photo_dir, "*.jpg"))
        + glob.glob(os.path.join(photo_dir, "*.png"))
    )

    if not photos:
        logger.error("No photos found in %s", photo_dir)
        return

    logger.info("=" * 60)
    logger.info("SmartClass Group Photo Attendance Test")
    logger.info("=" * 60)
    logger.info("Photos found:      %d", len(photos))
    logger.info("FAISS enrolled:    %d vectors", faiss_index.total_enrolled)
    logger.info(
        "Section filter:    %s (%d students)", filter_label, len(section_whitelist)
    )
    logger.info("Cosine threshold:  %.2f", CONFIG["cosine_threshold"])
    logger.info("Multi-scale:       %s", CONFIG["multi_scale"])
    logger.info(
        "API marking:       %s",
        (
            "ENABLED"
            if (args.api_url and args.token)
            else "disabled (pass --api-url + --token to enable)"
        ),
    )
    logger.info("")

    # Process each photo
    all_results = []
    all_students = {}

    for photo_path in photos:
        result = process_photo(
            detector, recognizer, faiss_index, photo_path, section_whitelist
        )
        if result:
            all_results.append(result)
            for s in result.get("students", []):
                sid = s["student_id"]
                if (
                    sid not in all_students
                    or s["similarity"] > all_students[sid]["best_similarity"]
                ):
                    all_students[sid] = {
                        "name": s["name"],
                        "student_id": sid,
                        "best_similarity": s["similarity"],
                        "seen_in": [],
                    }
                all_students[sid]["seen_in"].append(result["file"])

    # ── Summary Report ────────────────────────────────────────────────────────
    logger.info("")
    logger.info("=" * 60)
    logger.info("ATTENDANCE SUMMARY REPORT")
    logger.info("=" * 60)

    total_faces = sum(r["faces_detected"] for r in all_results)
    total_recognized = len(all_students)
    total_other_section = sum(r.get("faces_other_section", 0) for r in all_results)
    high_conf = sum(
        1
        for s in all_students.values()
        if s["best_similarity"] >= CONFIG["cosine_threshold"]
    )
    low_conf = total_recognized - high_conf

    logger.info("Total photos processed:        %d", len(all_results))
    logger.info("Total faces detected:          %d", total_faces)
    logger.info("Unique %s students:       %d", filter_label, total_recognized)
    logger.info("  Matched (>= threshold):      %d", high_conf)
    logger.info("  Matched (< threshold):       %d", low_conf)
    logger.info("  Other-section (skipped):     %d", total_other_section)
    logger.info("")

    # Per-photo table
    logger.info("Per-Photo Breakdown:")
    logger.info("%-45s %6s %6s %8s", "Photo", "Faces", "Match", "Time(ms)")
    logger.info("-" * 70)
    for r in all_results:
        logger.info(
            "%-45s %6d %6d %8.0f",
            r["file"][:45],
            r["faces_detected"],
            r["faces_recognized"],
            r["detection_ms"] + r["recognition_ms"],
        )

    # Attendance roster
    logger.info("")
    logger.info("ATTENDANCE ROSTER — %s (sorted by name):", filter_label)
    logger.info("-" * 70)
    for sid in sorted(all_students, key=lambda x: all_students[x]["name"]):
        s = all_students[sid]
        status = (
            "PRESENT ✓"
            if s["best_similarity"] >= CONFIG["cosine_threshold"]
            else "REVIEW ~"
        )
        logger.info(
            "  %-25s %-12s sim=%.3f  %s  (in %d photos)",
            s["name"],
            s["student_id"],
            s["best_similarity"],
            status,
            len(s["seen_in"]),
        )

    # ── API Attendance Marking ────────────────────────────────────────────────
    if args.api_url and args.token:
        logger.info("")
        logger.info("Marking attendance via API (%s)...", args.api_url)
        marked_ok = 0
        marked_fail = 0
        for sid in sorted(all_students):
            s = all_students[sid]
            if s["best_similarity"] >= CONFIG["cosine_threshold"]:
                ok = mark_attendance_via_api(
                    sid,
                    s["name"],
                    s["best_similarity"],
                    args.api_url,
                    args.token,
                    args.session_id,
                )
                if ok:
                    marked_ok += 1
                else:
                    marked_fail += 1
        logger.info(
            "API marking complete: %d succeeded, %d failed", marked_ok, marked_fail
        )
    else:
        logger.info("")
        logger.info(
            "(API marking skipped — run with --api-url <url> --token <jwt> to mark attendance)"
        )

    # Save JSON report
    report = {
        "test_timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "config": {
            "cosine_threshold": CONFIG["cosine_threshold"],
            "multi_scale": CONFIG["multi_scale"],
            "total_enrolled": faiss_index.total_enrolled,
            "section_filter": CONFIG.get("section_filter", {}),
            "section_whitelist_size": len(section_whitelist),
        },
        "summary": {
            "photos_processed": len(all_results),
            "total_faces_detected": total_faces,
            "unique_students_recognized": total_recognized,
            "other_section_filtered": total_other_section,
            "high_confidence": high_conf,
            "low_confidence": low_conf,
        },
        "per_photo": all_results,
        "attendance_roster": list(all_students.values()),
    }

    os.makedirs(CONFIG["output_dir"], exist_ok=True)
    report_path = os.path.join(CONFIG["output_dir"], "attendance_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    logger.info("")
    logger.info("Full report saved → %s", report_path)
    logger.info("Annotated images  → %s/", CONFIG["output_dir"])


if __name__ == "__main__":
    main()
