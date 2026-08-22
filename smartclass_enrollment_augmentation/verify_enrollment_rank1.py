"""
Control test: rank-1 self-recognition of the enrolled bundle.

Re-embeds each student's ORIGINAL enrollment portrait and searches the compiled
FAISS index. This isolates enrollment quality from classroom capture quality —
if these portraits resolve to the right student at high cosine, the bundle is
sound and any real-world shortfall is a capture problem, not an enrollment one.
"""

import csv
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

import faiss  # noqa: E402
from insightface.utils.face_align import norm_crop  # noqa: E402
from src.recognition.recognizer import InsightFaceRecognizer  # noqa: E402
from src.vision.detector import SCRFDDetector  # noqa: E402

BASE = os.path.abspath(".")
BUNDLE = os.path.join(BASE, "output", "master_faiss_bundle")
MANIFEST = os.path.join(BASE, "input", "students_test.csv")

index = faiss.read_index(os.path.join(BUNDLE, "faiss_index.bin"))
smap = json.load(open(os.path.join(BUNDLE, "student_map.json"), encoding="utf-8"))
records = smap["students"] if isinstance(smap, dict) else smap

pos_to_sid = {}
for rec in records:
    for i in rec.get("embedding_indices") or [rec.get("embedding_idx")]:
        if i is not None:
            pos_to_sid[int(i)] = rec.get("id") or rec.get("student_id")
enrolled = set(pos_to_sid.values())

providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
detector = SCRFDDetector(
    os.path.join(root_project_dir, "models", "scrfd_10g_bnkps.onnx"), {"providers": providers}
)
recognizer = InsightFaceRecognizer(
    os.path.join(root_project_dir, "models", "w600k_r50.onnx"), {"providers": providers}
)

rows = list(csv.DictReader(open(MANIFEST, encoding="utf-8-sig")))
hit = miss = skipped = 0
sims, misses = [], []

for r in rows:
    sid = r["student_id"].strip()
    if sid not in enrolled:
        continue
    p = r["photo_path"].strip().replace("\\", "/")
    if not os.path.isfile(p):
        alt = os.path.join(BASE, p[p.find("photos/"):]) if "photos/" in p else None
        if alt and os.path.isfile(alt):
            p = alt
        else:
            skipped += 1
            continue
    img = cv2.imread(p)
    if img is None:
        skipped += 1
        continue
    faces = detector.detect(img) or []
    if not faces:
        skipped += 1
        continue
    face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    emb = recognizer.get_embedding(norm_crop(img, face.kps)).astype(np.float32)
    emb /= max(float(np.linalg.norm(emb)), 1e-10)
    D, I = index.search(emb.reshape(1, -1), 1)
    sims.append(float(D[0][0]))
    if pos_to_sid.get(int(I[0][0])) == sid:
        hit += 1
    else:
        miss += 1
        if len(misses) < 8:
            misses.append((sid, pos_to_sid.get(int(I[0][0])), float(D[0][0])))

tested = hit + miss
s = np.array(sims) if sims else np.array([0.0])
print("=" * 62)
print("  RANK-1 SELF-RECOGNITION  (enrollment portraits vs bundle)")
print("=" * 62)
print(f"  students tested   : {tested}")
print(f"  rank-1 correct    : {hit}")
print(f"  rank-1 wrong      : {miss}")
print(f"  skipped           : {skipped}")
if tested:
    print(f"  RANK-1 ACCURACY   : {100.0 * hit / tested:.2f}%")
print(f"  mean top-1 cosine : {s.mean():.4f}")
print(f"  p05 top-1 cosine  : {np.percentile(s, 5):.4f}")
print(f"  min top-1 cosine  : {s.min():.4f}")
print(f"  above 0.48 gate   : {100 * (s >= 0.48).mean():.1f}%")
for m in misses:
    print(f"    MISS {m[0]} -> {m[1]} (cos={m[2]:.3f})")
print("=" * 62)
