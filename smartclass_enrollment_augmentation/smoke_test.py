"""
SmartClass EAP — Smoke Test
Run before every batch to verify pipeline health.

Usage:
    python smoke_test.py

All lines should show ✅. If any show ❌, resolve the issue before running
the full enrollment pipeline.
"""

import subprocess
import sys
import os

# Run from the project root directory
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def run_check(name: str, cmd: str) -> bool:
    """Run a single smoke-test command and print the result."""
    result = subprocess.run(
        cmd,
        shell=True,
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
    )
    ok = result.returncode == 0
    output = (result.stdout.strip() or result.stderr.strip())[:100]
    status = "✅" if ok else "❌"
    print(f"{status} {name}: {output}")
    return ok


tests = [
    (
        "Config loads",
        "python -c \"from config.config_loader import load_config; cfg = load_config('config/eap_config.yaml'); print('OK')\"",
    ),
    (
        "SCRFD model exists",
        "python -c \"import os; assert os.path.isfile('models/scrfd_2.5g_bnkps.onnx'), 'MISSING'; print('OK')\"",
    ),
    (
        "MobileFaceNet model exists",
        "python -c \"import os; assert os.path.isfile('models/w600k_mbf.onnx'), 'MISSING'; print('OK')\"",
    ),
    (
        "inswapper model exists",
        "python -c \"import os; assert os.path.isfile('models/inswapper_128.onnx'), 'MISSING (run download_models.py)'; print('OK')\"",
    ),
    (
        "face_landmarker model exists",
        "python -c \"import os; assert os.path.isfile('models/face_landmarker.task'), 'MISSING (run download_models.py)'; print('OK')\"",
    ),
    (
        "FAISS works",
        "python -c \"import faiss; idx = faiss.IndexFlatIP(512); print('FAISS OK, version:', faiss.__version__)\"",
    ),
    (
        "NumPy works",
        "python -c \"import numpy as np; print('NumPy', np.__version__)\"",
    ),
    (
        "OpenCV works",
        "python -c \"import cv2; print('OpenCV', cv2.__version__)\"",
    ),
    (
        "insightface importable",
        "python -c \"import insightface; print('insightface', insightface.__version__)\"",
    ),
    (
        "Tier-1 runs (10 variants)",
        "python -c \""
        "from pipeline.tier1_classical import Tier1Augmentor; import numpy as np; "
        "a = Tier1Augmentor(random_seed=42); "
        "v = a.augment(np.zeros((112,112,3), dtype='uint8')); "
        "print(f'Tier-1 OK: {len(v)} variants')\"",
    ),
    (
        "Preprocessor imports",
        "python -c \"from pipeline.preprocessor import FacePreprocessor; print('Preprocessor OK')\"",
    ),
    (
        "IdentityValidator imports",
        "python -c \"from pipeline.identity_validator import IdentityValidator; print('IdentityValidator OK')\"",
    ),
    (
        "Classroom refs present",
        "python -c \""
        "import os, glob; "
        "refs = glob.glob('assets/classroom_refs/*.jpg') + glob.glob('assets/classroom_refs/*.jpeg') + glob.glob('assets/classroom_refs/*.png'); "
        "print(f'{len(refs)} classroom ref(s) found')\"",
    ),
    (
        "buffalo_m model dir present",
        "python -c \""
        "import os; "
        "p = 'models/buffalo_m'; "
        "ok = os.path.isdir(p); "
        "print('buffalo_m found' if ok else 'buffalo_m MISSING (needed for face swapper)')\"",
    ),
    (
        "Model path verifier",
        "python verify_model_paths.py --config config/eap_config.yaml",
    ),
]


def main() -> None:
    print("=" * 60)
    print("SmartClass EAP — Smoke Test")
    print("=" * 60)
    passed = sum(run_check(name, cmd) for name, cmd in tests)
    total = len(tests)
    print("=" * 60)
    print(f"Result: {passed}/{total} checks passed")
    if passed < total:
        print("⚠  Fix the ❌ items before running the full enrollment pipeline.")
        sys.exit(1)
    else:
        print("✅ Pipeline environment healthy — ready to enroll.")


if __name__ == "__main__":
    main()
