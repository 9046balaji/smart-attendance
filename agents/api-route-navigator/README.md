---
title: API Route Navigator Agent
emoji: 🔀
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: 5.9.1
app_file: app.py
pinned: false
tags:
- ml-intern
---

# 🔀 API Route Navigator Agent

Interactive documentation and navigation for the VFSTR Attendance System FastAPI backend.

## Overview
This agent helps developers parse and interactively explore the FastAPI routing structure of the Smart Attendance backend. It acts as an intelligent assistant over the sprawling API landscape.

## Quick Start
1. Configure environment variables in `.env` (like `HF_TOKEN`).
2. Install dependencies via `pip install -r requirements.txt`.
3. Launch via `python app.py`.
4. Interact via the Gradio interface to ask questions about API routes.

## Router Modules Covered

| Router | Source File | Endpoints |
|--------|------------|-----------|
| Authentication | `auth_routes.py` | 5 |
| Attendance | `routes_phase2.py`, `section_attendance_routes.py` | 5 |
| Student Management | `student_enrollment_routes.py`, `section_enrollment_routes.py` | 7 |
| Sessions | `sessions_routes.py` | 5 |
| Timetable | `timetable_routes.py` | 5 |
| Reports | `legacy_summary.py`, `routes_phase2.py` | 5 |
| Dashboard | `dashboard_routes.py` | 4 |
| Webhooks | `webhook_routes.py` | 3 |
| Student Portal | `student_portal_routes.py` | 5 |
| System Operations | `system_ops.py` | 4 |
| Legacy / Other | `routes_v2.py`, `filters.py`, etc. | 4 |

## Configuration
| Variable | Description |
|----------|-------------|
| `HF_TOKEN` | Optional. Required for using inference models. |
| `API_DOCS_PATH` | Path to backend `openapi.json` or source folder if static parsing is enabled. |

## API Reference
The toolset exposes backend structures to the agent logic:
- `search_routes(query)`: Matches user queries to endpoint paths and docstrings.
- `get_route_details(route_id)`: Fetches precise parameters and response schemas for an endpoint.
- `list_modules()`: Enumerates routing groups (e.g., auth, attendance).

## Troubleshooting
- **No Routes Found**: Ensure the agent is pointed at the correct backend directory or `openapi.json`.
- **Gradio Launch Fails**: Confirm network ports (e.g., 7860) aren't blocked by a running dev server.

## Live Space

👉 [https://huggingface.co/spaces/balaji958685/api-route-navigator](https://huggingface.co/spaces/balaji958685/api-route-navigator)
