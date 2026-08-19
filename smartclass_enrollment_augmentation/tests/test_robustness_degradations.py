import os

import cv2
import numpy as np
from pipeline.preprocessor import FacePreprocessor


def degrade_image(img, blur_ksize=None, brightness_factor=None, noise_sigma=None):
    degraded = img.copy()
    if blur_ksize:
        degraded = cv2.GaussianBlur(degraded, (blur_ksize, blur_ksize), 0)
    if brightness_factor:
        hsv = cv2.cvtColor(degraded, cv2.COLOR_BGR2HSV)
        hsv = np.array(hsv, dtype=np.float64)
        hsv[:,:,2] = hsv[:,:,2] * brightness_factor
        hsv[:,:,2][hsv[:,:,2]>255] = 255
        hsv = np.array(hsv, dtype=np.uint8)
        degraded = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    if noise_sigma:
        noise = np.random.normal(0, noise_sigma, degraded.shape)
        degraded = degraded + noise
        degraded = np.clip(degraded, 0, 255).astype(np.uint8)
    return degraded

def test_robustness():
    import pytest
    model_path = "models/scrfd_2.5g_bnkps.onnx"
    if not os.path.exists(model_path):
        pytest.skip(f"Detector model '{model_path}' not found, skipping robustness integration test.")

    # Initialize preprocessor (will load SCRFD and MiniFASNet)
    preprocessor = FacePreprocessor(
        detector_model_path=model_path,
        use_gpu=False
    )

    # Get a real photo from the section relative to this test file
    test_dir = os.path.dirname(os.path.abspath(__file__))
    photo_dir = os.path.join(test_dir, "..", "photos", "sec-a")
    files = [f for f in os.listdir(photo_dir) if f.endswith('.png')]
    if not files:
        print("No photos found for robustness testing.")
        return

    test_file = os.path.join(photo_dir, files[0])
    print(f"Testing on {test_file}")

    img = cv2.imread(test_file)
    if img is None:
        print("Could not read image.")
        return

    degradations = [
        ("original", {}),
        ("mild_blur", {"blur_ksize": 7}),
        ("heavy_blur", {"blur_ksize": 15}),
        ("low_light", {"brightness_factor": 0.3}),
        ("extreme_dark", {"brightness_factor": 0.1}),
        ("noisy", {"noise_sigma": 30}),
        ("heavy_noise", {"noise_sigma": 60})
    ]

    for name, params in degradations:
        print(f"\n--- Testing Degradation: {name} ---")
        deg_img = degrade_image(img, **params)

        try:
            result = preprocessor.preprocess(deg_img)
            print(f"Result: {result.quality.status}")
            print(f"Reason: {result.quality.reason}")
        except Exception as e:
            print(f"Failed: {e}")

if __name__ == "__main__":
    test_robustness()
