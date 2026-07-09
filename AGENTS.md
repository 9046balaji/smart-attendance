# AGENTS.md — SmartClass AI Agent Guidance, Rules & Project Map

## 📖 Project Overview: SmartClass Attendance System

**SmartClass** is a production-grade, distributed face recognition platform designed to automate attendance marking in educational and enterprise environments under real-world constraints (e.g., long-distance group photos, motion blur, partial occlusion, and variable lighting).

### Key Architecture Components
1. **Edge Inference Engine ([src/](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src))**: Processes camera feeds locally on edge hardware (Raspberry Pi 5, NUCs) with SCRFD face detection, ByteTrack tracking, AdaFace/MobileFaceNet feature extraction, and FAISS vector matching.
2. **Central Backend API ([services/](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services))**: FastAPI application managing timetables, student records, enrollment vectors, and aggregating attendance events via Redis Streams.
3. **Web Dashboard ([frontend/](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend))**: React 18 / Vite / TypeScript / TailwindCSS application for administrators to view live logs, manage schedules, and override attendance.
4. **AI Enrollment Pipeline ([smartclass_enrollment_augmentation/](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_enrollment_augmentation))**: Standalone data-prep pipeline for onboarding students, applying image augmentation, RestoreFormer++ face restoration, and packaging FAISS vector indexes.
5. **AI Agent Ecosystem ([services/app/ai/](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app/ai))**: Smolagents-powered tools executing verification checks, vector database life-cycle management, and compliance checks (DPDP Act 2023).

---

## 📂 Root Directory Structure & Contents

Here is a quick reference guide of what each folder in the repository contains:

- 📍 [`.agents/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/.agents) — Local AI agent instructions, prompt templates, and project-scoped rules.
- 📍 [`agents/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/agents) — Definitions, tools, or custom configurations for the AI assistants.
- 📍 [`backup/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/backup) — Temporary backup archives for critical files (e.g., databases, model weights, config states).
- 📍 [`config/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/config) — Monitoring, visualization, and alerting configurations (e.g., Prometheus rules, Grafana dashboards, Loki configs).
- 📍 [`data/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/data) — Local persistence storage (e.g., SQLite databases, log dumps, exported reports).
- 📍 [`deployment/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/deployment) — Deployment-specific files, specialized Dockerfiles, and compose configurations.
- 📍 [`docs/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/docs) & [`system_docs/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/system_docs) — Technical design specifications, system flowcharts, compliance, and user manuals.
- 📍 [`edge/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/edge) & [`edge_adapters/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/edge_adapters) — Configs and bridge modules interfacing edge hardware sensors/cameras with the local vision pipeline.
- 📍 [`faiss_bundle/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/faiss_bundle) — Compiled, encrypted FAISS search indexes and student ID mappings used by edge nodes.
- 📍 [`frontend/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend) — The Web Dashboard built with React 18, Vite, TypeScript, and TailwindCSS.
  - [`src/api/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/api) — API handlers interfacing with the FastAPI backend.
  - [`src/components/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/components) — Reusable UI design system components.
  - [`src/pages/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/pages) — Main page views (Dashboard, Section view, Management, Settings).
  - [`src/store/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/frontend/src/store) — Zustand client-side state store.
- 📍 [`models/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/models) — Locally stored face detection (SCRFD) and feature extraction (MobileFaceNet/AdaFace) neural network weights.
- 📍 [`monitoring/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/monitoring) — Dockerized components for Prometheus, Grafana, and Loki log aggregations.
- 📍 [`photos testing/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/photos%20testing) — Sample images and datasets used for testing detectors, recognition quality, and pipeline accuracy.
- 📍 [`scripts/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/scripts) — Build scripts, environment setup utilities, and administrative helper commands.
- 📍 [`services/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services) — Core backend API written in FastAPI.
  - [`app/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/app) — FastAPI core, routers, database models, and background workers.
  - [`alembic/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/alembic) — Database migrations history and scripts.
  - [`postgres/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/postgres) — DB init SQL schemas and DDL scripts.
  - [`smartclass_common/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/services/smartclass_common) — Shared libraries linked for API execution.
- 📍 [`smartclass_common/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_common) — Shared Python package containing encryption (`crypto.py`), vector search (`faiss_search.py`), and standard utilities.
- 📍 [`smartclass_enrollment_augmentation/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/smartclass_enrollment_augmentation) — Standalone pipeline for photo verification, AI face restoration, student data augmentation, and compiling vector packages.
- 📍 [`src/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/src) — Edge inference node vision pipeline (SCRFD face detection, ByteTrack tracking, ADAFace recognition, and identity evidence assembly).
- 📍 [`tests/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/tests) — Integration and unit test suite (using Pytest) for both edge and backend components.
- 📍 [`test_output/`](file:///c:/Users/ggvfj/Downloads/All%20Projects/Smart_attendance/test_output) — Results, coverage report outputs, and artifacts generated during test execution.

---

## 📋 Repository Documentation Synchronization Rule

When working on, modifying, refactoring, adding, or deleting code or configuration files in `services/` or `src/`, AI agents **MUST** inspect and update the corresponding repository map documentation files to ensure they reflect the latest code structure and functionality:

- 📍 `services/app/service_folder_map.md` — Core configuration, data models, workers, utility modules, and core business services (`services/app/`).
- 📍 `services/app/service_folder_map_2.md` — All REST API router endpoints under `services/app/api/routers/`.
- 📍 `services/app/service_folder_map_3.md` — AI agent modules (`services/app/ai/`) and enrollment services (`services/app/services/enrollment/`).
- 📍 `services/app/service_folder_map_4.md` & `services/service_folder_map_4.md` — Service root infrastructure, Docker setup, Alembic migrations (`services/alembic/`), PostgreSQL initialization DDL, and operational scripts.
- 📍 `src/src_folder_map.md` — Edge vision detectors, face recognizers, multi-camera capture, ByteTrack multi-object tracking, and main pipeline orchestrator (`src/main_pipeline.py`).
- 📍 `src/src_folder_map_2.md` — Core edge infrastructure, Redis event delivery (`event_sender.py`), sync client, decision evidence engine, review queue, and Docker OTA update scripts.

---

## 🛠️ Maintenance Workflow Guidelines

1. **Check Map Files First**: Before making major architectural edits in `services/` or `src/`, review the relevant map file to understand dependencies and component responsibilities.
2. **Synchronize Changes**: After completing code edits or adding new files, update the corresponding map file immediately to record new functions, changed dependencies, or updated routes.
3. **Zero Redundancy**: Maintain clean separation between map files — every file in the project must be documented in exactly one map file without overlapping entries.
