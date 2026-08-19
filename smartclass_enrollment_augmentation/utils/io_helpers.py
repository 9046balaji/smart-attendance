"""
SmartClass EAP — I/O Helper Utilities

Safe file operations, CSV parsing, and directory management.
All file I/O is wrapped in try/except with meaningful error messages.
"""

import csv
import hashlib
import logging
import os
from collections.abc import Generator

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def safe_imread(image_path: str) -> np.ndarray:
    """Safely read an image from disk with validation.

    Args:
        image_path: Absolute or relative path to image file (JPEG/PNG).

    Returns:
        BGR numpy array of the loaded image.

    Raises:
        FileNotFoundError: If image_path does not exist.
        ValueError: If the file cannot be decoded as an image.
    """
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"Image file not found: {image_path}")

    file_size = os.path.getsize(image_path)
    if file_size > 20 * 1024 * 1024:  # 20MB max per FR-01
        raise ValueError(f"Image file too large ({file_size / 1e6:.1f}MB > 20MB): {image_path}")

    try:
        img = cv2.imread(image_path, cv2.IMREAD_COLOR)
    except cv2.error as e:
        raise ValueError(f"OpenCV failed to read image {image_path}: {e}") from e

    if img is None:
        raise ValueError(f"Cannot decode image (corrupt or unsupported format): {image_path}")

    h, w = img.shape[:2]
    if h < 100 or w < 100:  # Minimum 100x100 per FR-01
        raise ValueError(f"Image too small ({w}x{h}, minimum 100x100): {image_path}")

    return img


def compute_image_hash(image_path: str) -> str:
    """Compute SHA-256 hash of an image file's raw bytes.

    Used for the audit trail — the hash is stored, not the image itself.

    Args:
        image_path: Path to the image file.

    Returns:
        Hex-encoded SHA-256 hash string.

    Raises:
        FileNotFoundError: If the file does not exist.
        IOError: If the file cannot be read.
    """
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"File not found for hashing: {image_path}")

    try:
        sha = hashlib.sha256()
        with open(image_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha.update(chunk)
        return sha.hexdigest()
    except OSError as e:
        raise OSError(f"Failed to read file for hashing: {image_path}: {e}") from e


def load_student_csv(csv_path: str) -> Generator[dict, None, None]:
    """Load student records from a CSV manifest.

    Expected CSV columns:
    - Required: student_id, photo_path, year, section, and one of branch/department
    - Optional: name, roll_number, dob

    Notes:
    - branch/department are treated as aliases.
    - dob defaults to an empty string when missing.

    Args:
        csv_path: Path to students.csv file.

    Yields:
        Dict with keys:
        student_id, name, roll_number, branch,
        year, section, dob, photo_path.

    Raises:
        FileNotFoundError: If csv_path does not exist.
        ValueError: If required columns are missing.
    """
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    try:
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)

            if reader.fieldnames is None:
                raise ValueError(f"CSV file is empty: {csv_path}")

            # Verify required columns
            fieldnames = {name.strip() for name in reader.fieldnames if name}
            required = {"student_id", "photo_path", "year", "section"}
            missing = required - fieldnames
            if missing:
                raise ValueError(
                    f"CSV missing required columns {missing}. Found: {reader.fieldnames}"
                )
            if "branch" not in fieldnames and "department" not in fieldnames:
                raise ValueError(
                    "CSV missing required institutional column: provide either "
                    "'branch' or 'department'"
                )

            for row_num, row in enumerate(reader, start=2):
                student_id = row.get("student_id", "").strip()
                if not student_id:
                    logger.warning("Row %d: empty student_id, skipping", row_num)
                    continue

                photo_path = row.get("photo_path", "").strip()
                if not photo_path:
                    logger.warning(
                        "Row %d (student %s): empty photo_path, skipping",
                        row_num,
                        student_id,
                    )
                    continue

                branch = row.get("branch", "").strip() or row.get("department", "").strip()
                if not branch:
                    logger.warning(
                        "Row %d (student %s): missing branch/department, skipping",
                        row_num,
                        student_id,
                    )
                    continue

                year_raw = row.get("year", "").strip()
                if not year_raw:
                    logger.warning(
                        "Row %d (student %s): empty year, skipping",
                        row_num,
                        student_id,
                    )
                    continue
                try:
                    year = int(year_raw)
                except ValueError:
                    logger.warning(
                        "Row %d (student %s): invalid year '%s', skipping",
                        row_num,
                        student_id,
                        year_raw,
                    )
                    continue

                section = row.get("section", "").strip()
                if not section:
                    logger.warning(
                        "Row %d (student %s): empty section, skipping",
                        row_num,
                        student_id,
                    )
                    continue

                # Normalize Windows backslashes and handle cross-platform path resolution
                photo_path = photo_path.replace("\\", "/")
                if "/photos/" in photo_path:
                    idx = photo_path.find("/photos/")
                    photo_path = photo_path[idx + 1:]

                # Resolve photo path relative to CWD / /app / CSV directory if not absolute
                if not os.path.isabs(photo_path):
                    if os.path.isfile(photo_path):
                        pass  # Valid relative to CWD (e.g. /app/photos/...)
                    elif os.path.isfile(os.path.join("/app", photo_path)):
                        photo_path = os.path.join("/app", photo_path)
                    else:
                        csv_dir = os.path.dirname(os.path.abspath(csv_path))
                        photo_path = os.path.join(csv_dir, photo_path)

                # SEC-01 fix (audit §5): Path traversal guard.
                # Resolve to canonical absolute path (resolves .., symlinks, etc.)
                # and verify it stays within a trusted root.
                #
                # Trusted roots are:
                #   1. EAP_PROJECT_ROOT env var (set by enroll.py at startup)
                #   2. The CSV file's own directory (photos are often co-located)
                #
                # This prevents a malicious CSV from reading arbitrary files via:
                #   photo_path = ../../../../etc/passwd
                # while allowing photos in the same temp/work dir as the CSV.
                photo_path_abs = os.path.realpath(photo_path)
                csv_dir_abs = os.path.realpath(os.path.dirname(os.path.abspath(csv_path)))
                project_root_abs = os.path.realpath(
                    os.environ.get("EAP_PROJECT_ROOT", os.path.abspath("."))
                )

                def _under(base: str, target: str) -> bool:
                    return target.startswith(base + os.sep) or target == base

                if not (_under(project_root_abs, photo_path_abs) or
                        _under(csv_dir_abs, photo_path_abs)):
                    raise ValueError(
                        f"Row {row_num} (student {student_id}): photo_path escapes "
                        f"trusted roots. Rejected for security: {photo_path!r}"
                    )
                photo_path = photo_path_abs


                yield {
                    "student_id": student_id,
                    "name": row.get("name", "").strip(),
                    "roll_number": row.get("roll_number", "").strip(),
                    "branch": branch,
                    "year": year,
                    "section": section,
                    "dob": row.get("dob", "").strip(),
                    "photo_path": photo_path,
                    "target_path": row.get("target_path", "").strip(),
                }
    except csv.Error as e:
        raise ValueError(f"Failed to parse CSV {csv_path}: {e}") from e


def ensure_directory(dir_path: str) -> str:
    """Create a directory and all parent directories if they don't exist.

    Args:
        dir_path: Path to the directory to create.

    Returns:
        The absolute path to the created directory.

    Raises:
        OSError: If the directory cannot be created.
    """
    abs_path = os.path.abspath(dir_path)
    try:
        os.makedirs(abs_path, exist_ok=True)
    except OSError as e:
        raise OSError(f"Cannot create directory {abs_path}: {e}") from e
    return abs_path
