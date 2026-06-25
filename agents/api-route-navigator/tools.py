# ruff: noqa: PLR0911
import json

from src.route_analyzer import ALL_ROUTES


def format_json(obj):
    if obj is None:
        return ""
    return json.dumps(obj, indent=2, ensure_ascii=False)


def format_route_table(routes):
    if not routes:
        return "No routes found."
    lines = [
        "| Method | Endpoint | Description | Auth |",
        "|--------|----------|-------------|------|",
    ]
    for r in routes:
        lines.append(
            f"| **{r['method']}** | `{r['path']}` | {r['description']} | {r['auth']} |"
        )
    return "\n".join(lines)


def search_routes(query: str):
    query = query.lower()
    results = []
    for r in ALL_ROUTES:
        if (
            query in r["path"].lower()
            or query in r["description"].lower()
            or query in r["router"].lower()
        ):
            results.append(r)
    return results


def answer_faq(question):
    q = question.lower()
    if "student" in q and "section" in q:
        return """**Endpoint:** `GET /api/v1/sections/{section}/students`

**Auth:** `Authorization: Bearer <token>`

**Example:**
```bash
curl -H "Authorization: Bearer $TOKEN" \
  "https://api.vfstr.edu/api/v1/sections/AIML-3-A/students"
```

**Response:**
```json
{
  "section": "AIML-3-A",
  "students": [
    {"id": "2024CS001", "name": "John Doe", "roll_number": "21B01A0501"}
  ]
}
```"""
    elif "attendance manually" in q or ("manual" in q and "attendance" in q):
        return """**Endpoint:** `POST /api/v1/attendance/manual`

**Auth:** `Authorization: Bearer <token>`

**Body:**
```json
{
  "session_id": "uuid",
  "student_ids": ["2024CS001", "2024CS002"],
  "marked_by": "FAC001",
  "notes": "Manual override due to camera failure"
}
```

**cURL:**
```bash
curl -X POST https://api.vfstr.edu/api/v1/attendance/manual \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "uuid",
    "student_ids": ["2024CS001", "2024CS002"],
    "marked_by": "FAC001",
    "notes": "Manual override due to camera failure"
  }'
```"""
    elif "edge node" in q or "webhook" in q or "send attendance" in q:
        return """**Endpoint:** `POST /api/v1/webhook/attendance`

**Auth:** `X-Device-ID` + `X-API-Key` headers

**Body:**
```json
{
  "device_id": "edge-a101",
  "room_id": "A101",
  "student_id": "2024CS001",
  "confidence": 0.85,
  "timestamp": 1710000000.0,
  "session_id": "CS201_AIML-3-A_2026-03-15T09:00",
  "camera_id": "cam1",
  "processing_basis": "legitimate_interest",
  "edge_sig_algo": "HMAC-SHA256",
  "edge_signature": "abc123..."
}
```

**cURL:**
```bash
curl -X POST https://api.vfstr.edu/api/v1/webhook/attendance \
  -H "X-Device-ID: edge-a101" \
  -H "X-API-Key: $DEVICE_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "device_id": "edge-a101",
    "room_id": "A101",
    "student_id": "2024CS001",
    "confidence": 0.85,
    "timestamp": 1710000000.0,
    "session_id": "CS201_AIML-3-A_2026-03-15T09:00",
    "camera_id": "cam1",
    "processing_basis": "legitimate_interest",
    "edge_sig_algo": "HMAC-SHA256",
    "edge_signature": "abc123..."
  }'
```"""
    elif "bulk import" in q or ("bulk" in q and "student" in q):
        return """**Endpoint:** `POST /api/v1/students/bulk`

**Auth:** `Authorization: Bearer <token>` (Admin+)

**Body:**
```json
{
  "students": [
    {
      "student_id": "2024CS001",
      "name": "John Doe",
      "roll_number": "21B01A0501",
      "branch": "CSE",
      "section": "A",
      "email": "john@vfstr.edu"
    }
  ]
}
```

**cURL:**
```bash
curl -X POST https://api.vfstr.edu/api/v1/students/bulk \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d @students.json
```"""
    elif "health" in q and "check" in q:
        return """**Endpoint:** `GET /health`

**Auth:** None

**cURL:**
```bash
curl https://api.vfstr.edu/health
```

**Response:**
```json
{
  "status": "healthy",
  "version": "2.1.0",
  "database": "connected",
  "redis": "connected"
}
```"""
    elif "dashboard" in q or "statistics" in q:
        return """**Endpoint:** `GET /api/v1/dashboard/overview`

**Auth:** `Authorization: Bearer <token>`

**cURL:**
```bash
curl -H "Authorization: Bearer $TOKEN" \
  https://api.vfstr.edu/api/v1/dashboard/overview
```

**Response:**
```json
{
  "total_students": 4500,
  "total_sessions_today": 120,
  "avg_attendance_today": 82.5,
  "active_edge_nodes": 15,
  "pending_od_requests": 5,
  "defaulters_count": 45
}
```"""
    elif "login" in q or ("token" in q and "get" in q):
        return """**Endpoint:** `POST /api/v1/auth/login`

**Auth:** None

**Body:**
```json
{
  "username": "faculty@vfstr.edu",
  "password": "secure_password"
}
```

**cURL:**
```bash
curl -X POST https://api.vfstr.edu/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "username": "faculty@vfstr.edu",
    "password": "secure_password"
  }'
```

**Response:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "user": {
    "id": "FAC001",
    "name": "Dr. Smith",
    "role": "faculty"
  }
}
```"""
    elif "export" in q or "xlsx" in q or "excel" in q:
        return """**Endpoint:** `GET /api/v1/reports/export/xlsx`

**Auth:** `Authorization: Bearer <token>`

**Query params:** `?section=AIML-3-A&date_from=2026-01-01&date_to=2026-03-31&format=xlsx`

**cURL:**
```bash
curl -H "Authorization: Bearer $TOKEN" \
  "https://api.vfstr.edu/api/v1/reports/export/xlsx?section=AIML-3-A&date_from=2026-01-01&date_to=2026-03-31&format=xlsx" \
  -o report.xlsx
```"""
    elif "od request" in q or "od" in q:
        return """**Endpoint:** `POST /api/v1/portal/od-request`

**Auth:** `Authorization: Bearer <token>` (Student role)

**Body:**
```json
{
  "date_from": "2026-03-20",
  "date_to": "2026-03-22",
  "reason": "Hackathon participation",
  "document_url": "https://..."
}
```

**cURL:**
```bash
curl -X POST https://api.vfstr.edu/api/v1/portal/od-request \
  -H "Authorization: Bearer $STUDENT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "date_from": "2026-03-20",
    "date_to": "2026-03-22",
    "reason": "Hackathon participation",
    "document_url": "https://..."
  }'
```

**Response:**
```json
{"id": "OD-2026-001", "status": "pending"}
```"""
    elif "timetable" in q or "slots" in q:
        return """**Endpoint:** `GET /api/v1/timetable`

**Auth:** `Authorization: Bearer <token>`

**cURL:**
```bash
curl -H "Authorization: Bearer $TOKEN" \
  https://api.vfstr.edu/api/v1/timetable
```"""
    else:
        return "Try one of the dropdown questions, or type keywords like 'attendance', 'students', 'login', 'report' to see matching endpoints in the Route Explorer tab."
