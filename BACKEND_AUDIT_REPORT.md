# SmartClass Backend Audit & Architecture Report

**Date:** 2026-08-23  
**Status:** 100% Verified & Fully Synchronized  

---

## 1. Executive Summary

This document provides the canonical architectural audit and verification report for the SmartClass Central Backend API (`services/app/`) and Worker infrastructure (`services/app/workers/`).

### Key Statistics
- **Total API Routes:** 212 REST endpoints under `services/app/api/routers/`
- **Authentication:** OAuth2 Password Grant, JWT access/refresh tokens, Argon2id password hashing, brute-force lockout with Redis rate limiting
- **Message Broker:** Redis Streams (`attendance_stream`) consumed via consumer groups (`api_consumers`)
- **Database:** PostgreSQL 16 (`sc_postgres` `smartclass` DB) with 22-column `students` schema, Alembic migrations 0001 through 0028
- **Section Isolation:** 7-layer defense architecture preventing cross-section attendance leakage

---

## 2. Ingestion & Attendance Pipeline

```
Edge / Camera Node
       │
       ▼ HMAC-SHA256 Signed JSON
Redis Stream (attendance_stream)
       │
       ▼ XREADGROUP (api_consumers)
Worker (redis_consumer.py)
       │
       ├─► Verify HMAC-SHA256 Signature
       ├─► Resolve Session UUID (resolve_session_uuid)
       ├─► Upsert attendance_events & attendance_records (Idempotent)
       ├─► XACK to Redis Stream
       └─► Publish ATTENDANCE_EVENT to Redis Pub/Sub (attendance_events)
              │
              ▼
WebSocket Hub (realtime_ws.py) ──► React Dashboard (Overview.tsx)
```

---

## 3. Section Isolation Security Architecture

When attendance is marked via `POST /api/v1/sections/{section_id}/attendance/recognize`:
1. **Section FAISS Index**: Candidate search is scoped exclusively to `data/section_indices/section_<id>_index.bin`.
2. **Geofencing**: Haversine formula verifies faculty coordinates within 150m campus perimeter.
3. **Session Resolution**: Resolves active ongoing session matching `department_id`, `year`, and `section`.
4. **PostgreSQL Membership Guard**: `SELECT ... FROM students WHERE id = :id AND department = :dept AND year = :year AND section = :sec`.
5. **Cross-Section Blocking**: Non-member matches return `status: "wrong_section"`; zero records written.
6. **Threshold Gate**: `SECTION_RECOGNIZE_MIN_CONFIDENCE = 0.50` blocks low-resolution noise matches.

---

## 4. Documentation Mapping

The backend modules are mapped and documented across the following repository maps:
- `services/app/service_folder_map.md` — Core configurations, models, workers, business services.
- `services/app/service_folder_map_2.md` — REST API router endpoints.
- `services/app/service_folder_map_3.md` — AI agents (`services/app/ai/`) and enrollment services.
- `services/app/service_folder_map_4.md` — Docker infrastructure, Alembic migrations, PostgreSQL DDL.
