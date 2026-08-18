import os
import sys
import csv
import json
import cv2
import glob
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

print("[MASTER TEST] Running Full Evaluation on All 20 Real Classroom Photos against Unified Master FAISS Bundle (All 5 Sections - 360 Students)...")

# Strict Threshold: >= 0.55 required for Green match, < 0.55 marked RED NOT FOUND
STRICT_SCORE_THRESHOLD = 0.55

# Paths
base_dir = os.path.abspath(".")
photos_testing_dir = os.path.abspath(os.path.join(root_project_dir, "photos testing"))
manifest_master = os.path.join(base_dir, "input", "students_test.csv")
bundle_master_dir = os.path.join(base_dir, "output", "master_faiss_bundle")
visualizations_dir = os.path.join(base_dir, "output", "photos_testing_visualizations")
report_json = os.path.join(base_dir, "logs", "photos_testing_master_evaluation_report.json")

os.makedirs(visualizations_dir, exist_ok=True)

# Build student lookup dict from Master Manifest
student_info = {}
if os.path.exists(manifest_master):
    with open(manifest_master, "r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            sid = row.get("student_id")
            if sid:
                student_info[sid] = {
                    "name": row.get("name", ""),
                    "roll_number": row.get("roll_number") or row.get("reg_number") or sid,
                    "section": row.get("section", "")
                }

det_path = os.path.join(root_project_dir, "models", "scrfd_10g_bnkps.onnx")
if not os.path.exists(det_path):
    det_path = os.path.join(root_project_dir, "models", "det_500m.onnx")

rec_path = os.path.join(root_project_dir, "models", "w600k_r50.onnx")

detector = SCRFDDetector(det_path, {"providers": ["CUDAExecutionProvider", "CPUExecutionProvider"]})
recognizer = InsightFaceRecognizer(rec_path, {"providers": ["CUDAExecutionProvider", "CPUExecutionProvider"]})

# Load Unified Master FAISS index (360 students, 1011 vectors)
faiss_master = FAISSIndex(os.path.join(bundle_master_dir, "faiss_index.bin"), os.path.join(bundle_master_dir, "student_map.json"))
print(f"[MASTER TEST] Loaded Unified Master FAISS Bundle: {faiss_master.total_enrolled} vectors across all 5 sections!")

test_images = sorted(glob.glob(os.path.join(photos_testing_dir, "*.jpeg")) + glob.glob(os.path.join(photos_testing_dir, "*.jpg")) + glob.glob(os.path.join(photos_testing_dir, "*.png")))
print(f"[MASTER TEST] Evaluating {len(test_images)} real classroom photos on GPU...")

total_faces = 0
matched_faces = 0
not_found_faces = 0
image_evaluation_summary = []

for img_path in test_images:
    filename = os.path.basename(img_path)
    img = cv2.imread(img_path)
    if img is None:
        continue

    annotated = img.copy()
    faces = detector.detect(img)
    num_faces = len(faces) if faces else 0
    total_faces += num_faces

    img_matches = []

    if faces:
        for idx, face in enumerate(faces):
            bbox = [int(v) for v in face.bbox[:4]]
            kps = face.kps

            aligned = norm_crop(img, kps)
            embedding = recognizer.get_embedding(aligned)

            res = faiss_master.search(embedding, 1)

            x1, y1, x2, y2 = bbox

            score = 0.0
            matched_sid = None
            if res and hasattr(res, "student_id") and res.student_id:
                score = float(getattr(res, "score", getattr(res, "confidence", 0.0)))
                matched_sid = res.student_id

            if matched_sid and score >= STRICT_SCORE_THRESHOLD:
                matched_faces += 1
                s_meta = student_info.get(matched_sid, {})
                s_name = s_meta.get("name", "Unknown")
                s_reg = s_meta.get("roll_number", matched_sid)
                s_sec = s_meta.get("section", "")

                color = (0, 220, 0) # Green for match above threshold
                sec_tag = f" [Sec {s_sec}]" if s_sec else ""
                line1 = f"Reg: {s_reg}{sec_tag}"
                line2 = f"{s_name} [{score:.2f}]"
                img_matches.append({"status": "FOUND", "reg_number": s_reg, "name": s_name, "section": s_sec, "score": score})
            else:
                not_found_faces += 1
                color = (0, 0, 255) # Bright RED for NOT FOUND
                line1 = f"Face #{idx+1}"
                line2 = f"NOT FOUND ({score:.2f})"
                img_matches.append({"status": "NOT_FOUND", "best_score": score})

            # Draw bounding box
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            # Draw keypoint dots
            for (kx, ky) in kps:
                cv2.circle(annotated, (int(kx), int(ky)), 2, (0, 0, 255), -1)

            # Multiline text overlay banner above face
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.45
            thickness = 1

            (w1, h1), _ = cv2.getTextSize(line1, font, font_scale, thickness)
            (w2, h2), _ = cv2.getTextSize(line2, font, font_scale, thickness)
            box_w = max(w1, w2) + 8
            box_h = h1 + h2 + 10

            bg_y1 = max(0, y1 - box_h)
            bg_y2 = y1

            # Filled banner background
            cv2.rectangle(annotated, (x1, bg_y1), (x1 + box_w, bg_y2), color, -1)

            # Text (white text on filled banner)
            cv2.putText(annotated, line1, (x1 + 4, bg_y1 + h1 + 2), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
            cv2.putText(annotated, line2, (x1 + 4, bg_y1 + h1 + h2 + 6), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)

    out_file = os.path.join(visualizations_dir, f"master_detected_{filename}")
    cv2.imwrite(out_file, annotated)

    found_cnt = sum(1 for m in img_matches if m["status"] == "FOUND")
    nf_cnt = sum(1 for m in img_matches if m["status"] == "NOT_FOUND")
    print(f"[MASTER EVAL] {filename} -> {num_faces} faces detected | {found_cnt} FOUND (Green) | {nf_cnt} NOT FOUND (Red)")

    image_evaluation_summary.append({
        "filename": filename,
        "faces_detected": num_faces,
        "found_count": found_cnt,
        "not_found_count": nf_cnt,
        "matches": img_matches
    })

print(f"\n==================================================")
print(f" Master 5-Section Real-World Evaluation Complete!")
print(f" Total Real Classroom Photos      : {len(test_images)}")
print(f" Total Faces Detected on GPU      : {total_faces}")
print(f" Recognized Faces (Score >= {STRICT_SCORE_THRESHOLD:.2f}): {matched_faces} (Green)")
print(f" Unrecognized / Not Found Faces   : {not_found_faces} (Red)")
print(f" Visualizations Saved to         : {visualizations_dir}")
print(f"==================================================")

report_data = {
    "bundle": "master_5_sections",
    "strict_threshold": STRICT_SCORE_THRESHOLD,
    "total_images": len(test_images),
    "total_faces_detected": total_faces,
    "total_recognized_found": matched_faces,
    "total_not_found_red": not_found_faces,
    "images": image_evaluation_summary
}

os.makedirs(os.path.dirname(report_json), exist_ok=True)
with open(report_json, "w", encoding="utf-8") as f:
    json.dump(report_data, f, indent=2)

print(f"[REPORT] Master evaluation diagnostic report exported to: {report_json}")
