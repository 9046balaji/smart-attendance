import requests

# Static route data (fallback)
ROUTERS = {
    "Authentication": {
        "file": "auth_routes.py",
        "routes": [
            ("POST", "/api/v1/auth/login", "User login", "None"),
            ("POST", "/api/v1/auth/logout", "User logout", "Required"),
            ("POST", "/api/v1/auth/refresh", "Refresh token", "Required"),
            ("GET", "/api/v1/auth/me", "Current user info", "Required"),
            ("PUT", "/api/v1/auth/password", "Change password", "Required"),
        ],
        "examples": {
            "login": {
                "title": "Login Request / Response",
                "request": {
                    "username": "faculty@vfstr.edu",
                    "password": "secure_password",
                },
                "response": {
                    "access_token": "eyJ...",
                    "refresh_token": "eyJ...",
                    "token_type": "bearer",
                    "user": {"id": "FAC001", "name": "Dr. Smith", "role": "faculty"},
                },
            }
        },
    },
    "Attendance": {
        "file": "routes_phase2.py, section_attendance_routes.py",
        "routes": [
            ("GET", "/api/v1/attendance", "Query attendance events", "Faculty+"),
            (
                "POST",
                "/api/v1/attendance/manual",
                "Manual attendance override",
                "Faculty+",
            ),
            (
                "GET",
                "/api/v1/attendance/summary",
                "Attendance summary by student",
                "Faculty+",
            ),
            (
                "GET",
                "/api/v1/attendance/subject/{code}",
                "Subject-wise attendance",
                "Faculty+",
            ),
            (
                "GET",
                "/api/v1/sections/{section}/attendance",
                "Section attendance view",
                "Faculty+",
            ),
        ],
        "examples": {
            "query": {
                "title": "Query Attendance (GET /api/v1/attendance)",
                "request": None,
                "query_params": "?date_from=2026-01-01&date_to=2026-03-31&section=AIML-3-A&subject_code=CS201&student_id=2024CS001",
                "response": {
                    "events": [
                        {
                            "student_id": "2024CS001",
                            "status": "present",
                            "timestamp": "2026-03-15T09:00:00Z",
                            "session_id": "CS201_AIML-3-A_2026-03-15T09:00",
                        }
                    ]
                },
            },
            "manual": {
                "title": "Manual Attendance Override (POST /api/v1/attendance/manual)",
                "request": {
                    "session_id": "uuid",
                    "student_ids": ["2024CS001", "2024CS002"],
                    "marked_by": "FAC001",
                    "notes": "Manual override due to camera failure",
                },
                "response": {"status": "success", "marked": 2},
            },
        },
    },
    "Student Management": {
        "file": "student_enrollment_routes.py, section_enrollment_routes.py",
        "routes": [
            ("GET", "/api/v1/students", "List students (paginated)", "Faculty+"),
            ("GET", "/api/v1/students/{id}", "Get student details", "Faculty+"),
            ("POST", "/api/v1/students/bulk", "Bulk import students", "Admin+"),
            ("PUT", "/api/v1/students/{id}", "Update student", "Admin+"),
            ("DELETE", "/api/v1/students/{id}", "Delete student", "Admin+"),
            (
                "POST",
                "/api/v1/students/{id}/photo",
                "Upload enrollment photo",
                "Admin+",
            ),
            (
                "GET",
                "/api/v1/sections/{section}/students",
                "Students by section",
                "Faculty+",
            ),
        ],
        "examples": {
            "bulk": {
                "title": "Bulk Import Students (POST /api/v1/students/bulk)",
                "request": {
                    "students": [
                        {
                            "student_id": "2024CS001",
                            "name": "John Doe",
                            "roll_number": "21B01A0501",
                            "branch": "CSE",
                            "section": "A",
                            "email": "john@vfstr.edu",
                        }
                    ]
                },
                "response": {"imported": 1, "errors": []},
            },
            "section_students": {
                "title": "Get Students by Section (GET /api/v1/sections/{section}/students)",
                "request": None,
                "query_params": "GET /api/v1/sections/AIML-3-A/students",
                "response": {
                    "section": "AIML-3-A",
                    "students": [
                        {
                            "id": "2024CS001",
                            "name": "John Doe",
                            "roll_number": "21B01A0501",
                        }
                    ],
                },
            },
        },
    },
    "Sessions": {
        "file": "sessions_routes.py",
        "routes": [
            ("GET", "/api/v1/sessions", "List sessions", "Faculty+"),
            ("GET", "/api/v1/sessions/{id}", "Get session details", "Faculty+"),
            ("POST", "/api/v1/sessions", "Create session", "Faculty+"),
            ("PUT", "/api/v1/sessions/{id}", "Update session", "Faculty+"),
            ("DELETE", "/api/v1/sessions/{id}", "Delete session", "Admin+"),
        ],
        "examples": {},
    },
    "Timetable": {
        "file": "timetable_routes.py",
        "routes": [
            ("GET", "/api/v1/timetable", "List timetable slots", "Faculty+"),
            ("POST", "/api/v1/timetable", "Create slot", "Admin+"),
            ("PUT", "/api/v1/timetable/{id}", "Update slot", "Admin+"),
            ("DELETE", "/api/v1/timetable/{id}", "Delete slot", "Admin+"),
            ("POST", "/api/v1/timetable/import", "Import from Excel", "Admin+"),
        ],
        "examples": {},
    },
    "Reports": {
        "file": "legacy_summary.py, routes_phase2.py",
        "routes": [
            (
                "GET",
                "/api/v1/reports/attendance",
                "Generate attendance report",
                "Faculty+",
            ),
            ("GET", "/api/v1/reports/defaulters", "Students below 75%", "HOD+"),
            ("GET", "/api/v1/reports/od", "OD requests report", "Faculty+"),
            ("GET", "/api/v1/reports/condonation", "Condonation report", "Admin+"),
            ("GET", "/api/v1/reports/export/xlsx", "Export as Excel", "Faculty+"),
        ],
        "examples": {
            "params": {
                "title": "Report Query Parameters",
                "request": None,
                "query_params": "?section=AIML-3-A&date_from=2026-01-01&date_to=2026-03-31&format=xlsx",
                "response": {
                    "download_url": "/reports/attendance_AIML-3-A_2026-01-01_2026-03-31.xlsx"
                },
            }
        },
    },
    "Dashboard": {
        "file": "dashboard_routes.py",
        "routes": [
            ("GET", "/api/v1/dashboard/overview", "Overall statistics", "Faculty+"),
            (
                "GET",
                "/api/v1/dashboard/today",
                "Today's sessions and attendance",
                "Faculty+",
            ),
            ("GET", "/api/v1/dashboard/trends", "Attendance trends", "Faculty+"),
            ("GET", "/api/v1/dashboard/edge-nodes", "Edge node status", "Admin+"),
        ],
        "examples": {
            "overview": {
                "title": "Dashboard Overview (GET /api/v1/dashboard/overview)",
                "request": None,
                "response": {
                    "total_students": 4500,
                    "total_sessions_today": 120,
                    "avg_attendance_today": 82.5,
                    "active_edge_nodes": 15,
                    "pending_od_requests": 5,
                    "defaulters_count": 45,
                },
            }
        },
    },
    "Webhooks (Edge Nodes)": {
        "file": "webhook_routes.py",
        "routes": [
            (
                "POST",
                "/api/v1/webhook/attendance",
                "Receive attendance event",
                "Device Key",
            ),
            ("POST", "/api/v1/webhook/heartbeat", "Edge node heartbeat", "Device Key"),
            ("POST", "/api/v1/webhook/sync", "Request FAISS sync", "Device Key"),
        ],
        "examples": {
            "attendance": {
                "title": "Attendance Event Webhook (POST /api/v1/webhook/attendance)",
                "headers": {"X-Device-ID": "edge-a101", "X-API-Key": "<device_key>"},
                "request": {
                    "device_id": "edge-a101",
                    "room_id": "A101",
                    "student_id": "2024CS001",
                    "confidence": 0.85,
                    "timestamp": 1710000000.0,
                    "session_id": "CS201_AIML-3-A_2026-03-15T09:00",
                    "camera_id": "cam1",
                    "processing_basis": "legitimate_interest",
                    "edge_sig_algo": "HMAC-SHA256",
                    "edge_signature": "abc123...",
                },
                "response": {"status": "received", "event_id": "evt_123"},
            }
        },
    },
    "Student Portal": {
        "file": "student_portal_routes.py",
        "routes": [
            ("GET", "/api/v1/portal/me", "Student profile", "Student"),
            ("GET", "/api/v1/portal/attendance", "Own attendance", "Student"),
            ("GET", "/api/v1/portal/timetable", "Own timetable", "Student"),
            ("POST", "/api/v1/portal/od-request", "Submit OD request", "Student"),
            ("GET", "/api/v1/portal/od-requests", "Own OD requests", "Student"),
        ],
        "examples": {
            "od_request": {
                "title": "Submit OD Request (POST /api/v1/portal/od-request)",
                "request": {
                    "date_from": "2026-03-20",
                    "date_to": "2026-03-22",
                    "reason": "Hackathon participation",
                    "document_url": "https://...",
                },
                "response": {"id": "OD-2026-001", "status": "pending"},
            }
        },
    },
    "System Operations": {
        "file": "system_ops.py",
        "routes": [
            ("GET", "/health", "Health check", "None"),
            ("GET", "/metrics", "Prometheus metrics", "None"),
            ("GET", "/api/v1/system/status", "System status", "Admin+"),
            ("GET", "/api/v1/system/devices", "Edge node list", "Admin+"),
        ],
        "examples": {
            "health": {
                "title": "Health Check (GET /health)",
                "request": None,
                "response": {
                    "status": "healthy",
                    "version": "2.1.0",
                    "database": "connected",
                    "redis": "connected",
                },
            }
        },
    },
    "Legacy / Other": {
        "file": "routes_v2.py, filters.py, frontend_integration.py, audit_routes.py",
        "routes": [
            ("GET", "/api/v2/...", "Phase 1 VFSTR routes", "Faculty+"),
            ("GET", "/api/v1/filters/options", "Filter options", "Faculty+"),
            ("GET", "/api/v1/frontend/config", "Frontend config", "None"),
            ("GET", "/api/v1/audit/logs", "Audit logs", "Admin+"),
        ],
        "examples": {},
    },
}

# Flattened route list for search
ALL_ROUTES = []
for router_name, router_data in ROUTERS.items():
    for method, path, desc, auth in router_data["routes"]:
        ALL_ROUTES.append(
            {
                "router": router_name,
                "method": method,
                "path": path,
                "description": desc,
                "auth": auth,
            }
        )

# Role-based access matrix (list-of-lists for Gradio DataFrame)
ACCESS_MATRIX = [
    ["Own attendance", "Yes", "Yes", "Yes", "Yes", "Yes"],
    ["All attendance", "No", "Yes", "Yes", "Yes", "Yes"],
    ["Student management", "No", "No", "Read", "Yes", "Yes"],
    ["System config", "No", "No", "No", "Yes", "Yes"],
    ["User management", "No", "No", "No", "No", "Yes"],
    ["Reports / Export", "No", "Yes", "Yes", "Yes", "Yes"],
    ["Timetable edit", "No", "No", "No", "Yes", "Yes"],
    ["Dashboard view", "No", "Yes", "Yes", "Yes", "Yes"],
    ["Edge node webhooks", "No", "No", "No", "Device Key", "Device Key"],
]
ACCESS_HEADERS = ["Resource", "Student", "Faculty", "HOD", "Admin", "Superadmin"]


def fetch_routes_from_openapi(
    api_base_url: str = "http://localhost:8000",
) -> dict | None:
    """
    Auto-generate route list from live OpenAPI spec.

    Args:
        api_base_url: Base URL of the API server

    Returns:
        Dict of routers with auto-generated route information, or None if failed
    """
    try:
        # Fetch OpenAPI spec
        response = requests.get(f"{api_base_url}/openapi.json", timeout=5)
        response.raise_for_status()
        openapi_spec = response.json()

        # Parse routes from OpenAPI spec
        auto_routers = {}
        paths = openapi_spec.get("paths", {})

        for path, methods in paths.items():
            for method, spec in methods.items():
                if method.upper() in ["GET", "POST", "PUT", "DELETE", "PATCH"]:
                    # Extract route information
                    summary = spec.get("summary", "No description")
                    tags = spec.get("tags", ["Unknown"])
                    security = "Required" if spec.get("security") else "None"

                    # Group by first tag
                    router_name = tags[0] if tags else "Unknown"

                    if router_name not in auto_routers:
                        auto_routers[router_name] = {
                            "file": "auto-generated from OpenAPI",
                            "routes": [],
                            "examples": {},
                        }

                    auto_routers[router_name]["routes"].append(
                        (method.upper(), path, summary, security)
                    )

        return auto_routers

    except Exception as e:
        print(f"Failed to fetch routes from OpenAPI: {e}")
        return None


def get_routes_with_fallback(api_base_url: str = "http://localhost:8000") -> dict:
    """
    Get routes from OpenAPI spec with fallback to static data.

    Args:
        api_base_url: Base URL of the API server

    Returns:
        Dict of routers (auto-generated if possible, static fallback otherwise)
    """
    # Try to fetch from live API
    auto_routes = fetch_routes_from_openapi(api_base_url)

    if auto_routes:
        print(f"✅ Loaded {len(auto_routes)} routers from live OpenAPI spec")
        return auto_routes
    else:
        print("⚠️ Using static route data (OpenAPI fetch failed)")
        return ROUTERS
