import os

import cv2
import numpy as np
from utils.quality_checks import run_all_quality_checks


def auto_fix_image(img):
    # 1. Fix lighting (reduce overexposure/shadows)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l = clahe.apply(l)
    img_fixed = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)

    # 2. Fix blur/variance (sharpening to increase variance)
    kernel = np.array([[0, -1, 0], [-1, 5.5, -1], [0, -1, 0]])
    img_fixed = cv2.filter2D(img_fixed, -1, kernel)

    # 3. Enhance resolution slightly to pass 0.3MP if it's below
    h, w = img_fixed.shape[:2]
    mp = (h * w) / 1000000.0
    if mp < 0.3:
        scale = np.sqrt(0.35 / mp)
        img_fixed = cv2.resize(
            img_fixed, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC
        )

    return img_fixed


folder = r"c:\Users\ggvfj\Downloads\All Projects\Smart_attendance\smartclass_enrollment_augmentation\photos\sec-d"
for img_name in os.listdir(folder):
    if not img_name.endswith(".png"):
        continue
    img_path = os.path.join(folder, img_name)
    img = cv2.imread(img_path)

    print(f"\nTesting Original: {img_name}")
    print(run_all_quality_checks(img, strict=True)["status"])
    print(run_all_quality_checks(img, strict=True)["issues"])

    fixed = auto_fix_image(img)
    print(f"Testing Fixed: {img_name}")
    print(run_all_quality_checks(fixed, strict=True)["status"])
    print(run_all_quality_checks(fixed, strict=True)["issues"])
