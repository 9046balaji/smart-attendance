from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_grievance_mock():
    tickets_db = {
        "GRV-9821": {
            "id": 1,
            "ticket_no": "GRV-9821",
            "student_id": "221FA04001",
            "student_name": "D. Ananya",
            "subject_code": "CS201",
            "subject_name": "DBMS",
            "category": "attendance_correction",
            "title": "Camera missed recognition on July 10",
            "description": "I attended DBMS class at period 3 but was marked absent.",
            "status": "open",
            "priority": "HIGH",
            "assigned_to": None,
            "assigned_staff_name": None,
            "resolution": None,
            "created_at": "2026-07-11T10:00:00Z",
            "resolved_at": None,
        }
    }

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into grievances" in sql_str:
            tno = params.get("ticket_no", "GRV-TEST")
            tickets_db[tno] = {
                "id": 2,
                "ticket_no": tno,
                "student_id": params.get("student_id"),
                "student_name": "Test Student",
                "subject_code": params.get("subject_code"),
                "subject_name": "Test Subject",
                "category": params.get("category"),
                "title": params.get("title"),
                "description": params.get("description"),
                "status": "open",
                "priority": params.get("priority", "MEDIUM"),
                "assigned_to": None,
                "assigned_staff_name": None,
                "resolution": None,
                "created_at": "2026-08-21T10:00:00Z",
                "resolved_at": None,
            }
            result.mappings().first.return_value = tickets_db[tno]
        elif "update grievances" in sql_str and "set status" in sql_str:
            tid = params.get("tid")
            row = tickets_db.get(tid) or list(tickets_db.values())[0]
            row["status"] = params.get("status", "resolved")
            row["resolution"] = params.get("remarks", "Resolved")
            row["resolved_at"] = "2026-08-21T12:00:00Z"
            result.first.return_value = (row["ticket_no"],)
            result.mappings().first.return_value = row
        elif "update grievances" in sql_str and "set assigned_to" in sql_str:
            tid = params.get("tid")
            row = tickets_db.get(tid) or list(tickets_db.values())[0]
            row["assigned_to"] = params.get("uid")
            row["assigned_staff_name"] = "Dr. Staff"
            row["status"] = "assigned"
            result.first.return_value = (row["ticket_no"],)
            result.mappings().first.return_value = row
        elif "select" in sql_str and "where g.ticket_no" in sql_str:
            tid = params.get("tid")
            row = tickets_db.get(tid) or list(tickets_db.values())[0]
            result.mappings().first.return_value = row
        elif "select" in sql_str and "from grievances" in sql_str:
            result.mappings().all.return_value = list(tickets_db.values())
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_grievance_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_grievances(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/grievances")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "id" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_grievance(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "221FA04001", "role": "student", "name": "D. Ananya"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/grievances",
                json={
                    "student_id": "221FA04001",
                    "category": "attendance_correction",
                    "title": "Camera missed recognition",
                    "description": "Marked absent during period 3",
                },
            )
            assert res.status_code == 201
            data = res.json()
            assert data["student_id"] == "221FA04001"
            assert data["id"].startswith("GRV-")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_resolve_grievance(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "staff-1", "role": "faculty"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.patch(
                "/api/v1/grievances/GRV-9821/resolve",
                json={"remarks": "Verified logs and updated attendance to present", "status": "resolved"},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "resolved"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_assign_grievance(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.patch(
                "/api/v1/grievances/GRV-9821/assign",
                json={"assigned_to": "staff-102"},
            )
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "assigned"
    finally:
        app.dependency_overrides.clear()
