# Enrollment Models

## Why we use these models
This folder contains the core face models used by the SmartClass enrollment pipeline. 

During enrollment, each student photo is first cleaned and aligned, then converted into embeddings, and finally saved in a FAISS bundle. These models make that process accurate and consistent.

- `scrfd_2.5g_bnkps.onnx`: detects faces in the photo so we can crop and align them correctly.
- `w600k_mbf.onnx`: creates face embeddings (numeric identity vectors) used for matching and validation.
- `face_landmarker.task`: gives face landmarks for Tier-2 pose and angle augmentations.
- `inswapper_128.onnx`: helps place student faces into real classroom seat scenes for realistic variants.
- `minifasnet_v2.onnx`: runs anti-spoofing guardrails to prevent photos of screens or paper from being enrolled.
- `codeformer.pth`: used for AI face restoration to fix blurry/low-quality enrollment photos.
- `scrfd_10g_bnkps.onnx`: (optional) heavier, more accurate face detector.
- `adaface_ir_18.pt`: (optional) highly accurate PyTorch AdaFace recognizer model.
- `1k3d68.onnx`: (optional) 3D face alignment model for full InsightFace alignment pipeline.
You can download all of these using the `download_models.py` script located in the parent directory.

## In simple flow
- Detect and align face
- Create multiple realistic variants (lighting, pose, classroom context)
- Validate identity similarity
- Build final student embedding for recognition

Because of this, attendance recognition stays more reliable even when students are seen at different angles, with different lighting, or from classroom camera distance.
