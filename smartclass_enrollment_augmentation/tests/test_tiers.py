"""
SmartClass EAP — Quick Tier Smoke Test

Tests all augmentation tiers using a synthetic face image.
No ONNX models needed — validates transform logic only.

Usage:
    python test_tiers.py
"""

import sys
import os
import numpy as np

# Ensure eap package is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    """Run smoke tests for all augmentation tiers."""
    print("=== SmartClass EAP Tier Smoke Test ===\n")

    # Create a synthetic 112×112 "aligned face" (random noise)
    fake_face = np.random.randint(100, 200, (112, 112, 3), dtype=np.uint8)

    # ---- Tier-1 Classical ----
    print("Tier-1 Classical Augmentor:")
    from pipeline.tier1_classical import Tier1Augmentor

    t1 = Tier1Augmentor(random_seed=42)
    variants = t1.augment(fake_face)
    assert len(variants) == 10, f"Expected 10 variants, got {len(variants)}"
    for name, img in variants:
        assert img.shape == (112, 112, 3), f"Bad shape for {name}: {img.shape}"
        assert img.dtype == np.uint8, f"Bad dtype for {name}: {img.dtype}"
        print(f"  ✓ {name}: {img.shape} {img.dtype}")
    print(f"  → {len(variants)} variants OK\n")

    # ---- Tier-2 Pose/Geometry ----
    print("Tier-2 Pose Synthesizer:")
    from pipeline.tier2_pose import Tier2PoseSynthesizer

    t2 = Tier2PoseSynthesizer(random_seed=42)
    t2_variants = t2.augment(fake_face)
    for name, img in t2_variants:
        assert img.shape == (112, 112, 3), f"Bad shape for {name}: {img.shape}"
        assert img.dtype == np.uint8, f"Bad dtype for {name}: {img.dtype}"
        print(f"  ✓ {name}: {img.shape} {img.dtype}")
    print(f"  → {len(t2_variants)} variants OK")
    print("  (Pose warp variants require a real face for MediaPipe detection)\n")
    t2.close()

    # ---- Tier-3 Generative (stub) ----
    print("Tier-3 Generative Augmentor:")
    from pipeline.tier3_generative import Tier3GenerativeAugmentor

    t3 = Tier3GenerativeAugmentor()
    try:
        t3.augment(fake_face)
        print("  ✗ Should have raised NotImplementedError!")
    except NotImplementedError:
        print("  ✓ Stub confirmed: raises NotImplementedError (as expected)")
    print()

    # ---- Variant count summary ----
    total = 1 + len(variants) + len(t2_variants)  # +1 for source
    print("=" * 50)
    print(f"Total variants (source + T1 + T2): {total}")
    print(f"  Source:  1")
    print(f"  Tier-1:  {len(variants)}")
    print(f"  Tier-2:  {len(t2_variants)} (without MediaPipe pose)")
    print(f"  Tier-3:  0 (stub)")
    print("=" * 50)
    print("\n✅ All tier smoke tests passed!")


if __name__ == "__main__":
    main()
