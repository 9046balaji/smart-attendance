"""
SmartClass EAP — Synthetic Test Data Generator

Creates synthetic face-like images and a CSV manifest for smoke-testing
the pipeline without requiring real photographs.

Note: SCRFD is a real neural network — synthetic faces will likely be
rejected with "No face detected". For real augmentation testing, replace
with actual face photos (e.g. from LFW dataset or selfies).

Usage:
    python make_test_data.py
    python make_test_data.py --count 10
"""

import argparse
import csv
import os

import cv2
import numpy as np


def make_synthetic_face(seed: int) -> np.ndarray:
    """Create a minimal synthetic face-like image.

    Generates a 300x300 image with an oval face shape, eyes, nose,
    and mouth. This is enough to verify pipeline wiring but may not
    pass SCRFD detection (which expects real facial features).

    For actual testing, replace with real face photos.

    Args:
        seed: Random seed for reproducibility.

    Returns:
        BGR uint8 image of shape (300, 300, 3).
    """
    rng = np.random.RandomState(seed)
    img = np.ones((300, 300, 3), dtype=np.uint8) * 200

    # Skin-tone oval
    cv2.ellipse(img, (150, 150), (80, 100), 0, 0, 360, (180, 160, 140), -1)

    # Eyes
    cv2.circle(img, (120, 130), 10, (60, 40, 30), -1)
    cv2.circle(img, (180, 130), 10, (60, 40, 30), -1)

    # Eyebrows
    cv2.line(img, (100, 115), (140, 113), (90, 60, 50), 2)
    cv2.line(img, (160, 113), (200, 115), (90, 60, 50), 2)

    # Nose shadow
    cv2.circle(img, (150, 160), 5, (140, 120, 110), -1)
    cv2.line(img, (150, 140), (150, 158), (150, 130, 120), 1)

    # Mouth
    cv2.ellipse(img, (150, 185), (25, 10), 0, 0, 180, (120, 80, 80), -1)

    # Hair (top section)
    cv2.ellipse(img, (150, 80), (90, 50), 0, 180, 360, (40, 30, 25), -1)

    # Add subtle noise for realism
    noise = rng.randint(-15, 15, img.shape, dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    return img


def main() -> None:
    """Generate test data and CSV manifest."""
    parser = argparse.ArgumentParser(
        description="Generate synthetic test data for the EAP pipeline"
    )
    parser.add_argument(
        "--count",
        type=int,
        default=5,
        help="Number of synthetic students to generate (default: 5)",
    )
    parser.add_argument(
        "--output-dir",
        default="test_photos",
        help="Directory for generated images (default: test_photos)",
    )
    parser.add_argument(
        "--csv-path",
        default="students_test.csv",
        help="Path for the output CSV manifest (default: students_test.csv)",
    )
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    students = []
    for i in range(args.count):
        student_id = f"S{i + 1:03d}"
        photo_path = os.path.join(args.output_dir, f"{student_id}.jpg")

        img = make_synthetic_face(seed=i)
        cv2.imwrite(photo_path, img)

        students.append(
            {
                "student_id": student_id,
                "name": f"Student {i + 1}",
                "roll_number": f"R{i + 1:03d}",
                "photo_path": photo_path,
            }
        )
        print(f"  Created: {photo_path}")

    # Write CSV manifest
    with open(args.csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["student_id", "name", "roll_number", "photo_path"]
        )
        writer.writeheader()
        writer.writerows(students)

    print(f"\nGenerated {len(students)} synthetic students")
    print(f"CSV manifest: {args.csv_path}")
    print(
        "\nNote: Synthetic faces may not pass SCRFD detection. "
        "For real testing, replace images in test_photos/ with actual face photos."
    )


if __name__ == "__main__":
    main()
