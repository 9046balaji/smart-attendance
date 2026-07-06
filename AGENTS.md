# AGENTS.md — AI Agent Guidance & Rules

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
