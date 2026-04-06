# Enrollment Models

## Why we use these models
This folder contains the face models used by the SmartClass enrollment pipeline.

During enrollment, each student photo is first cleaned and aligned, then converted into embeddings, and finally saved in a FAISS bundle. These models make that process accurate and consistent.

- `scrfd_2.5g_bnkps.onnx`: detects faces in the photo so we can crop and align them correctly.
- `w600k_mbf.onnx`: creates face embeddings (numeric identity vectors) used for matching and validation.
- `face_landmarker.task`: gives face landmarks for Tier-2 pose and angle augmentations.
- `inswapper_128.onnx`: helps place student faces into real classroom seat scenes for realistic variants.

We use these models so one student photo can be turned into strong, real-world enrollment data that works better in classroom attendance conditions.

## In simple flow
- Detect and align face
- Create multiple realistic variants (lighting, pose, classroom context)
- Validate identity similarity
- Build final student embedding for recognition

Because of this, attendance recognition stays more reliable even when students are seen at different angles, with different lighting, or from classroom camera distance.
