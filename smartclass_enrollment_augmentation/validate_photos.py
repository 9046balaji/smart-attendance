#!/usr/bin/env python3
"""
validate_photos.py -- Pre-enrollment photo quality validation tool.

rec.md S12 (****): Add a pre-enrollment photo quality validation tool.
Improves user experience by flagging problematic photos BEFORE the full
enrollment pipeline runs, allowing operators to collect better photos.

Usage:
    python validate_photos.py --input data/all_students.csv
    python validate_photos.py --input data/all_students.csv --gpu --output-dir validation_output/
"""

import argparse
import csv
import os
import re
import sys
import time
from dataclasses import dataclass

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


@dataclass
class PhotoValidationResult:
    student_id: str
    name: str
    roll_number: str
    photo_path: str
    status: str  # PASS, FLAG, REVIEW, REJECT
    reason: str | None = None
    confidence: float = 0.0
    face_ratio: float = 0.0
    blur_score: float = 0.0
    estimated_yaw: float = 0.0
    estimated_pitch: float = 0.0
    retry_succeeded: bool = False
    error: str | None = None
    # Source-image gates from utils.quality_checks. The preprocessor grades the
    # detected face (confidence, face ratio, blur, pose) but never checks the
    # raw capture's resolution or exposure, so an under-lit or low-megapixel
    # photo could pass every downstream gate and still yield a weak embedding.
    resolution_status: str = ""
    lighting_status: str = ""
    source_issues: str = ""


#: Verdict ordering, least to most severe. Used to combine the source-image
#: gates with the preprocessor's face-level verdict.
_STATUS_SEVERITY = {"": 0, "PASS": 1, "FLAG": 2, "REVIEW": 3, "REJECT": 4}


def _worst_status(*statuses: str) -> str:
    """Return the most severe of the given verdicts."""
    worst = ""
    for s in statuses:
        if _STATUS_SEVERITY.get(s, 0) > _STATUS_SEVERITY.get(worst, 0):
            worst = s
    return worst or "PASS"


def _run_validation(preprocessor, student: dict) -> PhotoValidationResult:
    """Run quality checks on one student photo without full enrollment."""
    from utils.io_helpers import safe_imread
    from utils.quality_checks import check_lighting, check_resolution

    sid = student.get("student_id", "")
    name = student.get("name", "")
    roll = student.get("roll_number", "")
    path = student.get("photo_path", "")

    base = PhotoValidationResult(
        student_id=sid, name=name, roll_number=roll, photo_path=path, status="REJECT"
    )

    if not os.path.exists(path):
        base.error = f"Photo not found: {path}"
        base.reason = "file_not_found"
        return base

    try:
        img = safe_imread(path)

        result = preprocessor.preprocess(img)
        q = result.quality

        # Source-image gates grade the raw capture, which the preprocessor
        # never sees once it has cropped to the detected face. Resolution runs
        # after detection so the measured face ratio can be used: without it
        # the gate assumes the face fills 15% of the frame, which badly
        # under-estimates a tightly cropped ID photo.
        #
        # A gate that itself fails is an infrastructure fault, not evidence of
        # a bad photo, so it is recorded and skipped rather than being allowed
        # to turn a usable capture into a rejection.
        source_issues: list[str] = []
        try:
            light_check = check_lighting(img)
            base.lighting_status = light_check["status"]
            source_issues += light_check["issues"]

            res_check = check_resolution(img, face_ratio=q.face_ratio)
            base.resolution_status = res_check["status"]
            source_issues += res_check["issues"]
        except Exception as gate_err:  # noqa: BLE001 - gate must not decide the verdict
            base.resolution_status = base.resolution_status or "SKIPPED"
            base.lighting_status = base.lighting_status or "SKIPPED"
            source_issues.append(f"source gate unavailable: {gate_err}")

        base.source_issues = "; ".join(source_issues)
        base.status = q.status
        base.reason = q.reason
        base.confidence = q.confidence
        base.face_ratio = q.face_ratio
        base.blur_score = q.blur_score
        base.estimated_yaw = q.estimated_yaw
        base.estimated_pitch = q.estimated_pitch_ratio
        if getattr(q, "reason", "") and "low_conf_retry" in str(q.reason):
            base.retry_succeeded = True

        # Escalate on source-image problems. A photo can produce a confidently
        # detected face and still be too small or too dark to yield a usable
        # embedding, so the worst verdict across both stages wins.
        base.status = _worst_status(
            base.status, base.resolution_status, base.lighting_status
        )
        if source_issues and base.status != "PASS":
            base.reason = "; ".join(filter(None, [base.reason, base.source_issues]))
        return base

    except Exception as e:
        err_str = str(e)
        if "review" in err_str.lower():
            base.status = "REVIEW"
            base.reason = err_str
        elif "spoof" in err_str.lower():
            base.status = "REJECT"
            base.reason = err_str
        elif "rejected" in err_str.lower():
            base.status = "REJECT"
            base.reason = err_str
            m = re.search(r"confidence=([\d.]+)", err_str)
            if m:
                base.confidence = float(m.group(1))
            m = re.search(r"face_ratio=([\d.]+)", err_str)
            if m:
                base.face_ratio = float(m.group(1))
        else:
            base.status = "REJECT"
            base.reason = err_str
            base.error = err_str

        return base


def _print_summary(results):
    counts = {"PASS": 0, "FLAG": 0, "REVIEW": 0, "REJECT": 0}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1

    total = len(results)
    print("\n" + "=" * 60)
    print("  PHOTO VALIDATION SUMMARY")
    print("=" * 60)
    print(f"  Total photos : {total}")
    print(f"  PASS         : {counts['PASS']}  ({counts['PASS']/max(total,1)*100:.1f}%)")
    print(f"  FLAG         : {counts['FLAG']}  ({counts['FLAG']/max(total,1)*100:.1f}%)")
    print(f"  REVIEW       : {counts['REVIEW']}  ({counts['REVIEW']/max(total,1)*100:.1f}%)")
    print(f"  REJECT       : {counts['REJECT']}  ({counts['REJECT']/max(total,1)*100:.1f}%)")
    print("=" * 60)

    reject_reasons = {}
    for r in results:
        if r.status in ("REJECT", "REVIEW") and r.reason:
            key = r.reason.split(":")[0].split("(")[0].strip()[:60]
            reject_reasons[key] = reject_reasons.get(key, 0) + 1

    if reject_reasons:
        print("\n  FAILURE BREAKDOWN:")
        for reason, count in sorted(reject_reasons.items(), key=lambda x: -x[1]):
            print(f"    {count:4d}  {reason}")
    print()


def _write_csv(results, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    headers = ["student_id","name","roll_number","photo_path","status","reason",
               "confidence","face_ratio","blur_score","retry_succeeded",
               "resolution_status","lighting_status","source_issues"]

    all_path = os.path.join(output_dir, "validation_results.csv")
    with open(all_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        for r in results:
            w.writerow([r.student_id, r.name, r.roll_number, r.photo_path, r.status,
                r.reason or "", f"{r.confidence:.3f}", f"{r.face_ratio:.3f}",
                f"{r.blur_score:.1f}", r.retry_succeeded,
                r.resolution_status, r.lighting_status, r.source_issues])

    rejected = [r for r in results if r.status == "REJECT"]
    if rejected:
        rej_path = os.path.join(output_dir, "rejected_photos.csv")
        with open(rej_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(headers)
            for r in rejected:
                w.writerow([r.student_id, r.name, r.roll_number, r.photo_path, r.status,
                    r.reason or "", f"{r.confidence:.3f}", f"{r.face_ratio:.3f}",
                    f"{r.blur_score:.1f}", r.retry_succeeded,
                    r.resolution_status, r.lighting_status, r.source_issues])
        print(f"[EAP] Rejected  : {rej_path}  ({len(rejected)} students)")

    review = [r for r in results if r.status == "REVIEW"]
    if review:
        rev_path = os.path.join(output_dir, "review_queue.csv")
        with open(rev_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(headers)
            for r in review:
                w.writerow([r.student_id, r.name, r.roll_number, r.photo_path, r.status,
                    r.reason or "", f"{r.confidence:.3f}", f"{r.face_ratio:.3f}",
                    f"{r.blur_score:.1f}", r.retry_succeeded,
                    r.resolution_status, r.lighting_status, r.source_issues])
        print(f"[EAP] Review Q  : {rev_path}  ({len(review)} students)")

    print(f"[EAP] All results: {all_path}")


def _write_html(results, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, "photo_quality_report.html")
    status_colors = {"PASS":"#22c55e","FLAG":"#f59e0b","REVIEW":"#6366f1","REJECT":"#ef4444"}
    status_icons  = {"PASS":"PASS","FLAG":"FLAG","REVIEW":"REVIEW","REJECT":"REJECT"}
    counts = {"PASS": 0, "FLAG": 0, "REVIEW": 0, "REJECT": 0}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1

    rows = []
    for r in results:
        color = status_colors.get(r.status, "#6b7280")
        label = status_icons.get(r.status, r.status)
        retry_badge = '<span style="background:#0ea5e9;color:#fff;border-radius:4px;padding:1px 6px;font-size:0.75rem">retry</span>' if r.retry_succeeded else ""
        rows.append(f"<tr><td>{r.student_id}</td><td>{r.name}</td><td>{r.roll_number}</td>"
                    f"<td style='color:{color};font-weight:700'>{label}{retry_badge}</td>"
                    f"<td style='font-size:0.82rem;color:#94a3b8'>{(r.reason or '')[:80]}</td>"
                    f"<td>{r.confidence:.2f}</td><td>{r.face_ratio:.3f}</td><td>{r.blur_score:.0f}</td></tr>")

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<title>SmartClass EAP - Photo Quality Report</title>
<style>
  body{{font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px}}
  h1{{color:#7c3aed;margin-bottom:4px}}
  .sub{{color:#64748b;font-size:0.9rem;margin-bottom:20px}}
  .cards{{display:flex;gap:14px;margin:20px 0;flex-wrap:wrap}}
  .card{{background:#1e293b;border-radius:12px;padding:18px 24px;min-width:130px}}
  .card .val{{font-size:2.2rem;font-weight:800}}
  .card .lbl{{font-size:0.8rem;color:#94a3b8;margin-top:4px}}
  input{{background:#1e293b;border:1px solid #334155;border-radius:8px;padding:9px 14px;color:#e2e8f0;font-size:0.95rem;width:300px;margin-bottom:14px}}
  table{{width:100%;border-collapse:collapse;background:#1e293b;border-radius:12px;overflow:hidden}}
  th{{background:#0f172a;padding:10px 12px;text-align:left;font-size:0.78rem;color:#64748b;text-transform:uppercase;letter-spacing:0.05em}}
  td{{padding:9px 12px;border-bottom:1px solid #1e293b;font-size:0.85rem}}
  tr:hover td{{background:#263148}}
</style></head>
<body>
<h1>SmartClass EAP - Photo Quality Report</h1>
<div class="sub">Generated {time.strftime('%Y-%m-%d %H:%M:%S')} | {len(results)} photos checked</div>
<div class="cards">
  <div class="card"><div class="val" style="color:#22c55e">{counts['PASS']}</div><div class="lbl">PASS</div></div>
  <div class="card"><div class="val" style="color:#f59e0b">{counts['FLAG']}</div><div class="lbl">FLAG (enrolls with warning)</div></div>
  <div class="card"><div class="val" style="color:#6366f1">{counts['REVIEW']}</div><div class="lbl">REVIEW (possible spoof)</div></div>
  <div class="card"><div class="val" style="color:#ef4444">{counts['REJECT']}</div><div class="lbl">REJECT (needs new photo)</div></div>
</div>
<input id="s" placeholder="Search by name, ID, reason..." onkeyup="f()">
<table id="t"><thead><tr>
  <th>Student ID</th><th>Name</th><th>Roll</th><th>Status</th><th>Reason</th><th>Conf</th><th>Face%</th><th>Blur</th>
</tr></thead><tbody>{''.join(rows)}</tbody></table>
<script>function f(){{const v=document.getElementById('s').value.toLowerCase();document.querySelectorAll('#t tbody tr').forEach(r=>r.style.display=r.innerText.toLowerCase().includes(v)?'':'none')}}</script>
</body></html>"""

    with open(path, "w", encoding="utf-8") as hf:
        hf.write(html)
    print(f"[EAP] HTML report: {path}")


def main():
    parser = argparse.ArgumentParser(description="Pre-enrollment photo quality validator (rec.md S12)")
    parser.add_argument("--input", required=True, help="Path to students CSV file")
    parser.add_argument("--gpu", action="store_true", help="Use GPU for SCRFD detection")
    parser.add_argument("--output-dir", default="validation_output", help="Report output directory")
    args = parser.parse_args()

    from config.config_loader import load_config
    from pipeline.preprocessor import FacePreprocessor
    from utils.io_helpers import load_student_csv

    config = load_config("config/eap_config.yaml")
    detector_path = config["models"]["detector"]
    if not os.path.isabs(detector_path):
        detector_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), detector_path)

    print(f"[EAP] Loading SCRFD detector (GPU={args.gpu})...")
    preprocessor = FacePreprocessor(
        detector_model_path=detector_path,
        use_gpu=args.gpu,
        detector_mode=config["detector"]["mode"],
    )

    students = list(load_student_csv(args.input))
    print(f"[EAP] Validating {len(students)} photos from {args.input}...")

    from tqdm import tqdm
    results = [_run_validation(preprocessor, s) for s in tqdm(students, desc="Validating")]

    _print_summary(results)
    _write_csv(results, args.output_dir)
    _write_html(results, args.output_dir)

    reject_count = sum(1 for r in results if r.status == "REJECT")
    if reject_count > 0:
        print(f"\n[EAP] {reject_count} student(s) need new photos before enrollment.")
        sys.exit(1)


if __name__ == "__main__":
    main()
