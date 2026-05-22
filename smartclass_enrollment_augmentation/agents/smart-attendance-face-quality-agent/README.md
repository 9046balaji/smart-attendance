---
title: Smart Attendance - Face Quality Agent
emoji: 🎓
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: 5.34.2
app_file: app.py
pinned: false
license: mit
tags:
- face-recognition
- attendance
- quality-assessment
- smolagents
- ml-intern
---

# 🎓 Smart Attendance System - Face Quality Verification Agent

An AI-powered agent that evaluates student uploaded photos and determines if they are suitable for face recognition-based attendance marking.

## 🚀 What This Does

Students upload their enrollment photo → The agent runs **6 quality checks** → Gives a clear **ACCEPT/REJECT verdict** with actionable feedback.

### Quality Checks:
1. **📐 Resolution** - Is the image high enough resolution for face embeddings?
2. **👤 Face Detection** - Is exactly one face detected and properly framed?
3. **🔍 Sharpness** - Is the image sharp enough (not blurry)?
4. **💡 Lighting** - Is the lighting adequate (not too dark/bright)?
5. **🎯 Head Pose** - Is the student facing the camera?
6. **🕶️ Occlusion** - Are there sunglasses, masks, or obstructions?

## 🏫 Part of Smart Attendance System

This is the **enrollment quality gate** for a face recognition attendance system serving **15,000+ students**. The full system uses:

- **AuraFace v1** (`fal/AuraFace-v1`) - Face embeddings (Apache-2.0, production-safe)
- **AdaFace IR-101** - Best for CCTV low-quality recognition
- **SCRFD** - Real-time face detection for cameras
- **FAISS** - Vector search across 15K student embeddings (<1ms)

## 🛠️ Two Operating Modes

### 1. Standalone Mode (Default - No API key needed)
Pure rule-based analysis using OpenCV. Fast, reliable, works offline.

### 2. AI Agent Mode (Optional - Needs HF/OpenAI key)
Uses `smolagents` with a vision LLM (Qwen2.5-VL or GPT-4o) to provide natural language feedback alongside the technical checks.

## 📊 System Architecture

```
Student Upload → This Quality Agent → Accept → Generate Embedding → FAISS Index
                                    → Reject → Feedback to student

CCTV/Mobile → SCRFD Detect → Quality Filter → AdaFace Embed → FAISS Search → Mark Attendance
```

## 🔬 Models & Papers

| Component | Model | Paper | Accuracy |
|-----------|-------|-------|----------|
| Detection | SCRFD-10GF | InsightFace | WiderFace 95.4% AP |
| Quality | CR-FIQA | CVPR 2023 (arxiv:2112.06592) | NIST FATE top |
| Embedding | AdaFace IR-101 | CVPR 2022 (arxiv:2204.00964) | IJB-C 96.46% |
| Embedding | AuraFace v1 | ArcFace-based | LFW 99.65% |
| Search | FAISS IndexFlatIP | Meta | <1ms for 15K |

## 📦 Installation (Local)

```bash
pip install smolagents gradio numpy Pillow opencv-python-headless scipy
python app.py
```

## 🪪 License

MIT - Free for commercial use in your college deployment.
