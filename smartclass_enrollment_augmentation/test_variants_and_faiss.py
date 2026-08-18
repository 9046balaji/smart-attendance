import os
import sys
import csv
import json
import cv2
import numpy as np

if os.name == "nt":
    import torch
    torch_lib = os.path.join(os.path.dirname(torch.__file__), "lib")
    if os.path.exists(torch_lib):
        try:
            os.add_dll_directory(torch_lib)
        except Exception:
            pass

root_project_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, root_project_dir)
sys.path.insert(0, os.path.abspath("."))

from insightface.utils.face_align import norm_crop
from src.vision.detector import SCRFDDetector
from src.recognition.recognizer import InsightFaceRecognizer
from src.vision.faiss_search import FAISSIndex

print("[QA TEST] Starting Section A Variant Images & FAISS Vector Test...")

# Paths
base_dir = os.path.abspath(".")
manifest_path = os.path.join(base_dir, "input", "sec_a_manifest.csv")
variants_dir = os.path.join(base_dir, "output", "sec_a_variants")
bundle_dir = os.path.join(base_dir, "output", "sec_a_faiss_bundle")
report_json = os.path.join(base_dir, "logs", "sec_a_qa_test_report.json")

det_path = os.path.join(root_project_dir, "models", "det_500m.onnx")
rec_path = os.path.join(root_project_dir, "models", "w600k_mbf.onnx")

detector = SCRFDDetector(det_path, {"providers": ["CUDAExecutionProvider", "CPUExecutionProvider"]})
recognizer = InsightFaceRecognizer(rec_path, {"providers": ["CUDAExecutionProvider", "CPUExecutionProvider"]})

index_bin = os.path.join(bundle_dir, "faiss_index.bin")
student_map = os.path.join(bundle_dir, "student_map.json")
faiss_idx = FAISSIndex(index_bin, student_map)

print(f"[QA TEST] Loaded FAISS Bundle: {faiss_idx.total_enrolled} subcenter vectors.")

# 1. Inspect generated variant images
student_variant_folders = [f for f in os.listdir(variants_dir) if os.path.isdir(os.path.join(variants_dir, f))]
print(f"[QA TEST] Found {len(student_variant_folders)} student variant directories in {variants_dir}")

total_variants_found = 0
for folder in student_variant_folders:
    accepted_dir = os.path.join(variants_dir, folder, "accepted")
    if os.path.exists(accepted_dir):
        imgs = [i for i in os.listdir(accepted_dir) if i.endswith((".jpg", ".png"))]
        total_variants_found += len(imgs)

print(f"[QA TEST] Total accepted AI variant images generated: {total_variants_found}")

# 2. Vector search matching accuracy on real photos
with open(manifest_path, "r", encoding="utf-8-sig") as f:
    records = list(csv.DictReader(f))

matches = 0
total_tested = 0
detailed_results = []

for record in records:
    photo_path = record.get("photo_path")
    expected_id = record.get("student_id") or list(record.values())[0]
    student_name = record.get("name", "")
    if not photo_path or not os.path.exists(photo_path):
        continue

    img = cv2.imread(photo_path)
    faces = detector.detect(img)
    if not faces:
        detailed_results.append({"student_id": expected_id, "status": "NO_FACE_DETECTED", "score": 0.0})
        continue

    face = faces[0]
    bbox = face.bbox
    kps = face.kps

    aligned = norm_crop(img, kps)
    embedding = recognizer.get_embedding(aligned)

    res = faiss_idx.search(embedding, 1)
    total_tested += 1
    if res and hasattr(res, "student_id") and res.student_id:
        matched_id = res.student_id
        score = getattr(res, "score", getattr(res, "confidence", 0.0))
        is_correct = (matched_id == expected_id)
        if is_correct:
            matches += 1
        detailed_results.append({
            "student_id": expected_id,
            "matched_id": matched_id,
            "score": float(score),
            "status": "PASS" if is_correct else "MISMATCH"
        })
        print(f"[SEARCH] {expected_id} ({student_name}) -> {matched_id} | Score: {score:.4f} | {'OK' if is_correct else 'MISMATCH'}")
    else:
        detailed_results.append({
            "student_id": expected_id,
            "matched_id": None,
            "score": 0.0,
            "status": "NO_MATCH"
        })
        print(f"[SEARCH] {expected_id} ({student_name}) -> NO MATCH BELOW THRESHOLD")

accuracy = (matches / total_tested * 100.0) if total_tested > 0 else 0.0
print(f"\n==================================================")
print(f" Section A Real Photo Match Accuracy: {matches}/{total_tested} ({accuracy:.1f}%)")
print(f"==================================================")

# Save QA report
qa_summary = {
    "section": "A",
    "students_processed": len(records),
    "students_enrolled": len(student_variant_folders),
    "total_ai_variants_generated": total_variants_found,
    "vector_match_accuracy_pct": accuracy,
    "detailed_results": detailed_results
}

os.makedirs(os.path.dirname(report_json), exist_ok=True)
with open(report_json, "w", encoding="utf-8") as f:
    json.dump(qa_summary, f, indent=2)

print(f"[QA TEST] Detailed diagnostic report saved to: {report_json}")
