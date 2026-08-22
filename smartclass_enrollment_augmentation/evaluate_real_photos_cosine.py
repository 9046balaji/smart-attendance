"""
Real-classroom evaluation reported on TRUE cosine similarity.

``test_photos_testing_real.py`` reads ``res.score``. SearchResult has no such
attribute, so getattr silently falls back to ``res.confidence``, which is

    confidence = 1 / (1 + (1 - cosine))

a monotonic but heavily compressed remap: cosine 0.0 -> 0.500,
cosine 1.0 -> 1.000. Thresholding that at "0.55" is really thresholding cosine
at 0.182 — far below the 0.48 the enrollment pipeline itself uses for identity,
and close to the noise floor for ArcFace-family embeddings. This script reports
the raw cosine so the operating point is visible and honest.
"""

import csv
import glob
import json
import os
import sys

import cv2
import numpy as np

root_project_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, root_project_dir)
sys.path.insert(0, os.path.abspath("."))

if os.name == "nt":
    try:
        import torch

        torch_lib = os.path.join(os.path.dirname(torch.__file__), "lib")
        if os.path.exists(torch_lib):
            os.add_dll_directory(torch_lib)
    except Exception:
        pass

from insightface.utils.face_align import norm_crop  # noqa: E402
from src.recognition.recognizer import InsightFaceRecognizer  # noqa: E402
from src.vision.detector import SCRFDDetector  # noqa: E402

BASE = os.path.abspath(".")
PHOTOS = os.path.join(root_project_dir, "photos testing")
BUNDLE = os.path.join(BASE, "output", "master_faiss_bundle")
MANIFEST = os.path.join(BASE, "input", "students_test.csv")
OUT_JSON = os.path.join(BASE, "logs", "real_photo_cosine_evaluation.json")

# The enrollment pipeline's own identity floor (config: identity_check_threshold).
ENROLL_THRESHOLD = 0.48
# Operating points to report.
GATES = (0.20, 0.28, 0.35, 0.40, 0.45, 0.48, 0.55)

import faiss  # noqa: E402

index = faiss.read_index(os.path.join(BUNDLE, "faiss_index.bin"))
smap = json.load(open(os.path.join(BUNDLE, "student_map.json"), encoding="utf-8"))
records = smap["students"] if isinstance(smap, dict) else smap

pos_to_sid = {}
for rec in records:
    idxs = rec.get("embedding_indices") or [rec.get("embedding_idx")]
    for i in idxs:
        if i is not None:
            pos_to_sid[int(i)] = rec.get("id") or rec.get("student_id")

info = {}
with open(MANIFEST, encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        if row.get("student_id"):
            info[row["student_id"]] = row

det_path = os.path.join(root_project_dir, "models", "scrfd_10g_bnkps.onnx")
rec_path = os.path.join(root_project_dir, "models", "w600k_r50.onnx")
providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
detector = SCRFDDetector(det_path, {"providers": providers})
recognizer = InsightFaceRecognizer(rec_path, {"providers": providers})

images = sorted(
    glob.glob(os.path.join(PHOTOS, "*.jpeg"))
    + glob.glob(os.path.join(PHOTOS, "*.jpg"))
    + glob.glob(os.path.join(PHOTOS, "*.png"))
)
print(f"index: {index.ntotal} vectors | {len(records)} students | {len(images)} photos")

rows = []
for path in images:
    img = cv2.imread(path)
    if img is None:
        continue
    faces = detector.detect(img) or []
    for face in faces:
        x1, y1, x2, y2 = (float(v) for v in face.bbox[:4])
        emb = recognizer.get_embedding(norm_crop(img, face.kps)).astype(np.float32)
        emb /= max(float(np.linalg.norm(emb)), 1e-10)
        D, index_ids = index.search(emb.reshape(1, -1), 1)
        rows.append(
            {
                "photo": os.path.basename(path),
                "cosine": float(D[0][0]),
                "student_id": pos_to_sid.get(int(index_ids[0][0])),
                "face_px": float(min(x2 - x1, y2 - y1)),
                "det_conf": float(getattr(face, "det_score", 0.0)),
            }
        )

cos = np.array([r["cosine"] for r in rows])
px = np.array([r["face_px"] for r in rows])

print()
print("=" * 68)
print("  TRUE COSINE SIMILARITY  (top-1 against the enrolled bundle)")
print("=" * 68)
print(f"  faces            : {len(cos)}")
print(f"  mean             : {cos.mean():.4f}")
for q in (5, 25, 50, 75, 95):
    print(f"  p{q:02d}              : {np.percentile(cos, q):.4f}")
print(f"  min / max        : {cos.min():.4f} / {cos.max():.4f}")

print()
print("  Faces accepted at each cosine gate:")
for g in GATES:
    n = int((cos >= g).sum())
    tag = "  <-- enrollment identity floor" if abs(g - ENROLL_THRESHOLD) < 1e-9 else ""
    tag += "  <-- what the old test really used" if abs(g - 0.20) < 0.02 else ""
    print(f"    cosine >= {g:.2f}  {n:4d}/{len(cos)}  ({100*n/len(cos):5.1f}%){tag}")

print()
print("=" * 68)
print("  FACE SIZE vs MATCH QUALITY")
print("=" * 68)
edges = [0, 40, 60, 80, 120, 10**6]
labels = ["<40px", "40-60px", "60-80px", "80-120px", ">120px"]
print(f"  {'face size':<12s} {'n':>5s} {'mean cos':>9s} {'>=0.48':>8s} {'>=0.40':>8s}")
for i, lab in enumerate(labels):
    m = (px >= edges[i]) & (px < edges[i + 1])
    if not m.any():
        continue
    c = cos[m]
    print(
        f"  {lab:<12s} {m.sum():5d} {c.mean():9.4f} "
        f"{100*(c>=0.48).mean():7.1f}% {100*(c>=0.40).mean():7.1f}%"
    )

json.dump(
    {
        "faces": len(rows),
        "mean_cosine": float(cos.mean()),
        "percentiles": {f"p{q}": float(np.percentile(cos, q)) for q in (5, 25, 50, 75, 95)},
        "accept_counts": {f"{g:.2f}": int((cos >= g).sum()) for g in GATES},
        "rows": rows,
    },
    open(OUT_JSON, "w", encoding="utf-8"),
    indent=2,
)
print(f"\nwrote {OUT_JSON}")
