# SmartClass Attendance System v3.0

A production-grade, distributed face recognition platform designed to automate attendance marking under real-world constraints (e.g., long-distance group photos, motion blur, partial occlusion, and variable lighting). 

The system leverages edge AI nodes in classrooms communicating securely with a central orchestration server, providing an end-to-end solution with web dashboards, automated AI enrollment pipelines, and built-in AI agent microservices.

---

## 🏗️ System Architecture

The SmartClass architecture is split into five primary components:

1. **Edge Inference Node**: A lightweight computer (e.g., Raspberry Pi 5, Intel NUC) running highly optimized vision pipelines. It processes camera feeds locally (SCRFD detection, ByteTrack tracking, quality filtering, MobileFaceNet embedding extraction, and thread-safe FAISS matching) to preserve bandwidth and privacy.
2. **Central Backend API**: A robust FastAPI application managing timetables, student records, enrollment vectors, and aggregating attendance events via a Redis Stream message broker.
3. **AI Agent Ecosystem**: A suite of `smolagents`-powered AI agents running inside the backend API to handle photo quality verification, diagnostics, enrollment automation, and compliance tasks.
4. **Web Dashboard**: A React 18 / Vite / TypeScript / TailwindCSS application for administrators and faculty to view attendance, manage sections, monitor edge node health, and request overrides.
5. **AI Enrollment Pipeline (EAP)**: A standalone pipeline for onboarding students, generating multi-variant image augmentations, executing **RestoreFormer++** high-fidelity face restoration, and packaging FAISS vector indexes.

---

## ✨ Key Features

### 📡 Edge Engine Capabilities
* **Global Identity Evidence Engine:** Accrues statistical consensus across 3-5 frames before marking attendance, eliminating single-frame decision failures.
* **Multi-Scale Detection:** Uses SCRFD/RetinaFace optimized ONNX models for tiny-face detection in dense classroom crowds.
* **Temporal Liveness Verification:** Rejects static spoofs and rigid hand-held screen replay attacks by checking track bounding box variance.
* **Dual-Model Embedding:** Fuses embeddings from AdaFace (ViT) and MobileFaceNet for robust verification.
* **Offline Resilience:** If the central server is unreachable, events are queued into an encrypted local SQLite buffer and retried automatically.

### 🧠 FastAPI AI Agent Suite
* **Photo Quality Verification Agent:** (`smolagents` ToolCallingAgent) Runs 6 diagnostic checks (resolution, blur, brightness, pose, occlusion, face count) with interactive LLM feedback or rule-based fallback.
* **System Diagnostics Agent:** Restricted to `superadmin`. Runs instant docker/system health checks, GPU diagnostics, and enqueues deep troubleshooting tasks.
* **Student Enrollment Operations Agent:** Manages bulk section enrollments and retries for failed tasks.
* **FAISS Vector Index Lifecycle Agent:** Handles structural validation, backups/restores, index compaction, and compliance deletions.
* **Compliance Agent:** Proxies compliance queries to a standalone microservice to ensure DPDP Act 2023 compliance.

### 📊 Central Platform & Dashboard
* **Real-time Monitoring:** WebSocket/Redis Stream pushes live attendance events directly to the dashboard.
* **Section Scanner:** Geofenced campus photo capturing allows instructors to scan sections directly via the dashboard.
* **Enterprise Reporting:** Generates university-formatted multi-sheet Excel reports (.xlsx) with VFSTR letterheads, color-coded attendance summaries, and exam eligibility rosters.

---

## 🛠️ Technology Stack

| Domain | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.11, FastAPI, SQLAlchemy (Async), PostgreSQL |
| **Event / Message Bus** | Redis 7, Redis Streams |
| **AI Agents** | smolagents, Hugging Face, Transformers |
| **Edge AI / Vision** | ONNX Runtime, OpenCV, SCRFD, ByteTrack, PyTorch, FAISS |
| **Frontend Web** | React 18, Vite, TypeScript, TailwindCSS, Zustand, Recharts |
| **Observability / DevOps** | Docker, Docker Compose, Prometheus, Grafana, Loki, Alertmanager |

---

## 🚀 Getting Started

### Prerequisites
* **Docker** & **Docker Compose**
* **Python 3.10+** (if running scripts or enrollment locally)
* **Node.js 20+** & **npm 9+** (for frontend development)

### Quick Start (Core Docker Stack)

1. **Clone the repository:**
   ```bash
   git clone https://github.com/9046balaji/smart-attendance
   cd smart-attendance
   ```

2. **Set up environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env and set secure passwords and keys (especially POSTGRES_PASSWORD, JWT_SECRET_KEY, etc.)
   ```

3. **Start the core services:**
   ```bash
   docker compose up -d --build
   ```

4. **Access the Application:**
   * **Web Dashboard:** [http://localhost:5173](http://localhost:5173) (credentials: `admin` / `Admin@VFSTR#2026` after seeding)
   * **Central API Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
   * **Prometheus Metrics:** [http://localhost:9090](http://localhost:9090)

---

## 📈 Enterprise Monitoring Stack (Observability)

To spin up the application with full Prometheus/Grafana metrics, Loki log aggregation, Alertmanager notifications, and exporter bridges:

```bash
docker compose -f docker-compose.integrated.yml up -d --build
```

### Port Mapping & External URLs

| Service | Port | Description |
| :--- | :--- | :--- |
| **Frontend Web** | `http://localhost:5173` | React Dashboard / Student Portal |
| **FastAPI Backend** | `http://localhost:8000` | Central API docs (`/docs`) |
| **PostgreSQL** | `localhost:5433` | Database (Host Port) |
| **Redis** | `localhost:6379` | Message Broker & Cache (Host Port) |
| **Grafana** | `http://localhost:3000` | Analytics & Monitoring Dashboards |
| **Prometheus** | `http://localhost:9090` | Time Series Metrics Database |
| **Alertmanager** | `http://localhost:9093` | Alert Deduplication & Routing |
| **Loki** | `http://localhost:3100` | Log Ingestion Service |
| **Edge Metrics** | `http://localhost:9100/metrics` | Edge Pipeline Health |
| **Mobile Bridge** | `http://localhost:8090` | Edge Selfie Attendance Endpoint |

---

## 🗄️ Database Initialization & Seeding

After the database container is healthy, run the migrations and seed reference data (campuses, departments, and default superadmin credentials):

```bash
# Apply migrations (usually handled on api startup, but can be forced)
docker compose exec api alembic upgrade head

# Seed initial data (VFSTR Guntur campus, departments, and default 'admin' user)
# On Windows Host:
$env:DATABASE_URL="postgresql+asyncpg://sc_user:changeme_with_strong_password@localhost:5433/smartclass"
python services/scripts/seed_vfstr_data.py
```
> [!NOTE]
> The default seeded superadmin credentials are:
> * **Username:** `admin`
> * **Password:** `Admin@VFSTR#2026`

---

## 🧠 AI Enrollment Pipeline (EAP) Usage

The enrollment pipeline converts student photos into FAISS vector indices for local edge verification.

### 1. Pre-enrollment Photo Validation
Identify blur, poor lightning, occlusion, or spoofing beforehand to avoid downstream errors:

```bash
cd smartclass_enrollment_augmentation
pip install -r requirements.txt
python download_models.py
python validate_photos.py --input data/students.csv --gpu
```
This generates a quality report at `validation_output/photo_quality_report.html` and enqueues problematic images in `validation_output/review_queue.csv`.

### 2. Full Enrollment Execution
Once validated, run the enrollment pipeline to generate robust augmented vector entries:

```bash
python enroll.py --input data/students.csv --output ./faiss_bundle/
```
The output bundle contains:
* `faiss_index.bin` - Encrypted vector search index
* `student_map.json` - Encrypted student ID metadata mapper
* `enrollment_report.html` - Visual quality and summary report

*For detailed instructions, refer to [Enrollment Pipeline Architecture](docs/ENROLLMENT_PIPELINE_ARCHITECTURE.md).*

---

## 🔐 Compliance & Security

The platform is designed to align with the **DPDP Act 2023**:
* **No Video Retention:** Raw video frames are processed in-memory and immediately purged.
* **Biometric Irreversibility:** Faces are converted to unidirectional 512-dimensional embeddings. Raw images cannot be reconstructed from the FAISS database.
* **Encrypted Transmission:** Core database vectors are AES-256-GCM encrypted. Keys are distributed to Edge Nodes using secure APIs.
* **Right-to-Erasure:** Students can request data removal; the FAISS Agent dynamically deletes matching vector indices (`DELETE /api/v1/agent/faiss/student/{student_id}`) and compacts the index.

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE.md](LICENSE.md) file for details.
