#!/usr/bin/env python3
r"""Build EAP enrollment CSV from VFSTR student datasets and photo directory.

Usage:
    python build_manifests.py \
        --data-files data/collage\ data/B.\ Tech..\ Details\ -\ 2025-29.csv \
        --photo-dir photos \
        --output all_students.csv
"""

from __future__ import annotations

import argparse
import csv
import glob
import os
from collections import Counter

try:
    import pandas as pd
except ImportError:
    pd = None

BRANCH_FULL_NAMES = {
    "cse": "Computer Science and Engineering",
    "aiandml": "AI and Machine Learning",
    "ece": "Electronics and Communication Engineering",
    "ecevlsi": "ECE (VLSI)",
    "ds": "Data Science",
    "csecs": "CSE (Cyber Security)",
    "biotech": "Biotechnology",
    "bi": "Bioinformatics",
    "it": "Information Technology",
    "eee": "Electrical and Electronics Engineering",
    "ra": "Robotics and Automation",
    "civil": "Civil Engineering",
    "mech": "Mechanical Engineering",
    "ft": "Food Technology",
    "chem": "Chemical Engineering",
    "bm": "Bio-Medical Engineering",
    "cseiot": "CSE (IoT)",
    "ag": "Agriculture Engineering",
    "tt": "Textile Technology",
    "csbs": "CSE (Business Systems)",
}

VALID_BRANCHES = set(BRANCH_FULL_NAMES.keys())


def get_enrollment_year(reg_no: str) -> int:
    """Derive 4-digit enrollment year from register number prefix."""
    prefix = str(reg_no).strip()[:2]
    try:
        return 2000 + int(prefix)
    except ValueError:
        return 2000


def build_photo_index(photo_dir: str) -> dict[str, str]:
    """Build case-insensitive lookup map: filename stem -> absolute image path."""
    index: dict[str, str] = {}
    for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
        pattern = os.path.join(photo_dir, "**", ext)
        for path in glob.glob(pattern, recursive=True):
            stem = os.path.splitext(os.path.basename(path))[0].upper().strip()
            index[stem] = os.path.abspath(path)
    return index


def find_photo(student_id: str, vuid: str, photo_index: dict[str, str]) -> str | None:
    """Find student photo by Registerno or Vuid variations."""
    candidates = [
        student_id.upper(),
        student_id.lower(),
        vuid.upper(),
        vuid.lower(),
        vuid.replace("-", "_").upper(),
    ]
    for key in candidates:
        if key in photo_index:
            return photo_index[key]
    return None


def load_vfstr_data(path: str):
    """Load VFSTR CSV/XLSX with support for shifted header rows."""
    if pd is None:
        raise RuntimeError("pandas is required to execute load_vfstr_data")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        raw = pd.read_excel(path, header=None)
        header_idx = None
        for i in range(min(20, len(raw))):
            row = [str(x).strip() for x in raw.iloc[i].tolist()]
            if "Registerno" in row and "Name" in row:
                header_idx = i
                break
        if header_idx is None:
            raise ValueError(f"Could not locate header row in {path}")
        header = [str(x).strip() for x in raw.iloc[header_idx].tolist()]
        df = raw.iloc[header_idx + 1 :].copy()
        df.columns = header
    else:
        try:
            df = pd.read_csv(path, skiprows=1, header=0, low_memory=False)
            if "Registerno" not in df.columns:
                raise ValueError("Header not found after skiprows")
        except Exception:
            df = pd.read_csv(path, header=0, low_memory=False)

    df = df.dropna(how="all")
    if "Registerno" not in df.columns:
        raise ValueError(f"Required column 'Registerno' missing in {path}")
    df = df[df["Registerno"].notna()]
    df = df[df["Registerno"].astype(str).str.strip().str.lower() != "registerno"]
    return df


def _norm_text(value: object) -> str:
    text = str(value).strip()
    if text.lower() in ("nan", "none", "null"):
        return ""
    return text


def process_student(
    row: pd.Series,
    photo_index: dict[str, str],
    warn_missing_photo: bool = True,
) -> dict | None:
    """Convert source row into EAP manifest row."""
    reg_no = _norm_text(row.get("Registerno", ""))
    name = _norm_text(row.get("Name", ""))
    branch = _norm_text(row.get("Branch", "")).lower()
    section = _norm_text(row.get("Section", "")).upper()
    vuid = _norm_text(row.get("Vuid", ""))
    dob = _norm_text(row.get("Date of Birth", ""))
    gender_raw = _norm_text(row.get("Gender", "")).lower()

    if not reg_no or not name or not branch or not section:
        return None

    if branch not in VALID_BRANCHES:
        print(f"  [SKIP] Registerno={reg_no} Name='{name}' invalid branch='{branch}'")
        return None

    if gender_raw in ("m", "male"):
        gender = "M"
    elif gender_raw in ("f", "female"):
        gender = "F"
    else:
        gender = "U"

    enrollment_year = get_enrollment_year(reg_no)
    photo_path = find_photo(reg_no, vuid, photo_index)
    if photo_path is None and warn_missing_photo:
        print(
            f"  [WARN] Missing photo for {reg_no} ({name}); "
            f"expected {reg_no}.jpg or {vuid}.jpg"
        )

    roll_number = vuid if vuid else reg_no
    branch_upper = branch.upper()

    return {
        "student_id": reg_no,
        "name": name,
        "roll_number": roll_number,
        "branch": branch_upper,
        "year": enrollment_year,
        "section": section,
        "dob": dob,
        "gender": gender,
        "photo_path": photo_path or "",
        "enrollment_year": str(enrollment_year),
        "target_path": f"{enrollment_year}/{branch_upper}/{section}",
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build EAP enrollment CSV from VFSTR data"
    )
    parser.add_argument(
        "--data-files",
        nargs="+",
        required=True,
        help="VFSTR student detail CSV/XLSX files",
    )
    parser.add_argument(
        "--photo-dir",
        required=True,
        help="Root photo directory (photos named by Registerno or Vuid)",
    )
    parser.add_argument(
        "--output",
        default="all_students.csv",
        help="Output EAP CSV path",
    )
    parser.add_argument(
        "--no-photo-warn",
        action="store_true",
        help="Suppress missing-photo warnings",
    )
    args = parser.parse_args()

    print(f"Indexing photos in {args.photo_dir}...")
    photo_index = build_photo_index(args.photo_dir)
    print(f"  Found {len(photo_index)} photos")

    all_students: list[dict] = []
    skipped = 0

    for data_file in args.data_files:
        print(f"Loading: {data_file}")
        df = load_vfstr_data(data_file)
        print(f"  {len(df)} student records")

        for _, row in df.iterrows():
            result = process_student(
                row,
                photo_index,
                warn_missing_photo=not args.no_photo_warn,
            )
            if result is None:
                skipped += 1
                continue
            all_students.append(result)

    if not all_students:
        raise SystemExit("ERROR: No valid student records generated")

    fieldnames = [
        "student_id",
        "name",
        "roll_number",
        "branch",
        "year",
        "section",
        "dob",
        "gender",
        "photo_path",
        "target_path",
    ]

    output_dir = os.path.dirname(os.path.abspath(args.output))
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_students)

    missing_photos = sum(1 for s in all_students if not s["photo_path"])
    print(f"\nDone: {len(all_students)} students written to {args.output}")
    print(f"  Skipped (invalid/incomplete): {skipped}")
    print(f"  Missing photos: {missing_photos}")

    paths = Counter(s["target_path"] for s in all_students)
    print(f"\nSection summary ({len(paths)} unique sections):")
    for path, count in sorted(paths.items())[:20]:
        print(f"  {path}: {count} students")
    if len(paths) > 20:
        print(f"  ... and {len(paths) - 20} more sections")


if __name__ == "__main__":
    main()
