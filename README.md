# SmartClass Attendance System v3.0

A production-grade, distributed face recognition platform designed to automate attendance marking in real-world constraints such as long-distance group photos, motion blur, partial occlusion, and poor lighting. 

The system leverages edge AI nodes in classrooms communicating securely with a central orchestration server, providing an end-to-end solution with web dashboards and automated AI enrollment pipelines.

---

## 🏗️ System Architecture

The SmartClass architecture is split into four primary components:

1. **Edge Inference Node**: A lightweight computer (e.g., Raspberry Pi 5, Intel NUC) running highly optimized ONNX face recognition pipelines inside classrooms. Processes video streams locally to preserve bandwidth and privacy.
2. **Central Backend API**: A robust FastAPI application managing timetables, student records, enrollment vectors, and aggregating attendance events via a Redis message broker.
3. **Web Dashboard**: A React/Vite-based modern web application for administrators and faculty to view attendance, manage sections, and monitor edge node health.
4. **AI Enrollment Pipeline**: A dedicated AI agent pipeline for onboarding students. It performs automated Face Image Quality Assessment (FIQA), structural alignment, and data augmentation to generate highly robust FAISS vector indices.

---

## ✨ Key Features

### Edge Engine Capabilities
* **Global Identity Evidence Engine:** Shifts from frame-by-frame inference to tracking identities across time. Accrues statistical consensus across 3-5 frames before marking attendance.
* **Multi-Scale Detection:** Uses optimized SCRFD/RetinaFace for tiny-face detection in dense classroom crowds.
* **Face Quality Weighted Recognition:** Final similarity scores dynamically adjust based on face size and blur metrics. Low-quality crops lose voting power to prevent false positives.
* **Dual-Model Embedding:** Fuses embeddings from AdaFace (ViT) and MobileFaceNet for robust verification.
* **Offline Resilience:** If the central server is unreachable, attendance events are queued securely into an encrypted SQLite buffer.

### Central Platform & Dashboard
* **Real-time Monitoring:** WebSocket/Redis streams push live attendance events directly to the dashboard.
* **Section Scanner:** Instructors can bypass edge nodes and capture live photos directly via the web app using geofenced mobile capabilities.
* **Microservices Ready:** Built with Docker, utilizing PostgreSQL for persistence and Redis for asynchronous event queues.

### AI Automated Enrollment
* **Automated FIQA:** Rejects low-quality student enrollment photos automatically.
* **Generative Augmentation:** Synthesizes variations of lighting, contrast, and minor pose shifts from a single photo to create dense multi-variant FAISS vector entries.
* **Atomic Deployments:** Compiles FAISS indices and securely pushes them as deployable bundles to Edge nodes.

---

## 🛠️ Technology Stack

| Domain | Technologies |
| :--- | :--- |
| **Backend API** | Python, FastAPI, SQLAlchemy (Async), PostgreSQL |
| **Event / Message Bus** | Redis, Redis Streams |
| **Edge AI / Vision** | ONNX Runtime, OpenCV, SCRFD, ByteTrack, FAISS |
| **Frontend Web**| React, Vite, TailwindCSS, Zustand, Radix UI |
| **Deployment / DevOps**| Docker, Docker Compose, Prometheus |

---

## 🚀 Getting Started

### Prerequisites
* **Docker** & **Docker Compose**
* **Python 3.10+** (if running modules locally without Docker)
* **Node.js 18+** (for local frontend development)

### Quick Start (Docker Compose)

The easiest way to spin up the entire platform (Database, Redis, API, Worker, Edge Node, Frontend, and Prometheus) is via Docker Compose.

1. **Clone the repository:**
   ```bash
   git clone https://github.com/your-org/smartclass.git
   cd smartclass
   ```

2. **Set up environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env and set secure passwords and keys
   ```

3. **Start the infrastructure:**
   ```bash
   docker-compose up -d --build
   ```

4. **Access the Application:**
   * **Web Dashboard:** [http://localhost:5173](http://localhost:5173)
   * **Central API Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
   * **Prometheus Metrics:** [http://localhost:9090](http://localhost:9090)

---

## 🧠 AI Enrollment Pipeline Usage

To enroll students into the FAISS index (generating vector bundles for the Edge Nodes):

```bash
cd smartclass_enrollment_augmentation
pip install -r requirements.txt

# Run the enrollment agent/pipeline
python pipeline/orchestrator.py --config config/pipeline_config.yaml
```

*For more details on the AI pipelines, view the [Enrollment Pipeline Architecture](docs/ENROLLMENT_PIPELINE_ARCHITECTURE.md).*

---

## 🔐 Compliance & Security

The system is engineered for compliance with the **DPDP Act 2023**:
* **No Video Retention:** Raw video frames are analyzed in memory (`<15ms`) and immediately purged.
* **Biometric Irreversibility:** Faces are converted directly into unidirectional 512-dimensional float arrays (embeddings). Raw faces cannot be reverse-engineered from the vector index.
* **Encrypted Transmission:** Edge nodes communicate with the central server via mTLS and encrypted payloads.
* **Consent Management:** The API layers respect student consent flags; un-consented individuals are ignored by the edge matcher.

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE.md](LICENSE.md) file for details.


### 🎛️ Monitoring Configuration & Stack

