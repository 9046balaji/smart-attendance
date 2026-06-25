"""
SmartClass EAP — Smoke Test
Run before every batch to verify pipeline health.

Usage:
    python smoke_test.py

All lines should show ✅. If any show ❌, resolve the issue before running
the full enrollment pipeline.
"""

import os
import subprocess
import sys

# Run from the project root directory
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def run_check(name: str, cmd: str) -> bool:
    """Run a single smoke-test command and print the result."""
    env = os.environ.copy()
    env["KMP_DUPLICATE_LIB_OK"] = "TRUE"
    result = subprocess.run(
        cmd,
        shell=True,
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
        env=env,
    )
    ok = result.returncode == 0
    output = (result.stdout.strip() or result.stderr.strip())[:100]
    status = "[PASS]" if ok else "[FAIL]"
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
        'python -c "'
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
        'python -c "'
        "import os, glob; "
        "refs = glob.glob('assets/classroom_refs/*.jpg') + glob.glob('assets/classroom_refs/*.jpeg') + glob.glob('assets/classroom_refs/*.png'); "
        "print(f'{len(refs)} classroom ref(s) found')\"",
    ),
    (
        "Model path verifier",
        "python verify_model_paths.py --config config/eap_config.yaml",
    ),
    (
        "MediaPipe available (P0-4)",
        "python -c \"import mediapipe as mp; print('MediaPipe', mp.__version__)\"",
    ),
    (
        "FAISS HNSW works (P0-3)",
        'python -c "'
        "import faiss; import numpy as np; "
        "idx = faiss.IndexHNSWFlat(512, 32, faiss.METRIC_INNER_PRODUCT); "
        "v = np.random.randn(1, 512).astype('float32'); "
        "v = v / np.linalg.norm(v); "
        "idx.add(v); "
        "print('HNSW OK: ntotal=%d' % idx.ntotal)\"",
    ),
    (
        "scikit-learn available (P0-2)",
        "python -c \"from sklearn.cluster import KMeans; print('sklearn OK')\"",
    ),
    (
        "DBSCAN cosine clustering (P1-3)",
        'python -c "'
        "import numpy as np; "
        "from sklearn.cluster import DBSCAN; "
        "rng = np.random.RandomState(42); "
        "vecs = rng.randn(20, 512).astype('float32'); "
        "vecs = vecs / np.linalg.norm(vecs, axis=1, keepdims=True); "
        "labels = DBSCAN(eps=0.5, min_samples=3, metric='cosine').fit_predict(vecs); "
        "print('DBSCAN OK: %d clusters, %d outliers' % (len(set(labels)-{-1}), (labels==-1).sum()))\"",
    ),
    (
        "DriftHealer imports (P1-3)",
        "python -c \"from hub.drift_healer import DriftHealer, DriftHealerConfig; print('DriftHealer OK')\"",
    ),
    (
        "PostgreSQL connection (P1-2)",
        'python -c "'
        "import os, sys; "
        "url = os.getenv('DATABASE_URL', ''); "
        "(print('PostgreSQL not configured (OK for flat FAISS-only mode)'), sys.exit(0)) if not url else None; "
        "from sqlalchemy import create_engine; "
        "engine = create_engine(url); "
        "engine.connect().close(); "
        "print('PostgreSQL connection OK')\"",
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
        print(
            "[WARNING] Fix the [FAIL] items before running the full enrollment pipeline."
        )
        sys.exit(1)
    else:
        print("Pipeline environment healthy — ready to enroll.")


if __name__ == "__main__":
    main()
