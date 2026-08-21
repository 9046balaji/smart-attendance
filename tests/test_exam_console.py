from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from app.core.database import get_db
from app.core.security import get_current_user
from services.app.main import app


def build_db_exam_mock():
    halls_db = {
        "Sora Hall A": {
            "id": 1,
            "room_name": "Sora Hall A",
            "capacity": 60,
            "assigned_invigilator_id": "FAC01",
            "assigned_invigilator_name": "Dr. A. Srinivas",
            "session_time": "FN (09:30 AM - 12:30 PM)",
            "total_assigned_students": 45,
            "status": "published",
        }
    }

    invigilators_db = [
        {"id": "FAC01", "name": "Dr. A. Srinivas", "department": "CS", "assigned_halls": ["Sora Hall A"]},
        {"id": "FAC02", "name": "Mrs. K. Radha", "department": "AI", "assigned_halls": ["NUC Lab 3"]},
    ]

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into exam_halls" in sql_str:
            rname = params.get("rname", "Room 101")
            halls_db[rname] = {
                "id": 2,
                "room_name": rname,
                "capacity": params.get("cap", 40),
                "assigned_invigilator_id": "FAC01",
                "assigned_invigilator_name": "Faculty Staff",
                "session_time": "FN (09:30 AM - 12:30 PM)",
                "total_assigned_students": 0,
                "status": "draft",
            }
            result.mappings().first.return_value = halls_db[rname]
        elif "select" in sql_str and "from exam_halls" in sql_str:
            result.mappings().all.return_value = list(halls_db.values())
        elif "select" in sql_str and "from users u" in sql_str:
            result.mappings().all.return_value = invigilators_db
        elif "select" in sql_str and "from students s" in sql_str:
            result.mappings().all.return_value = [
                {
                    "student_id": "221FA04001",
                    "student_name": "D. Ananya",
                    "branch": "CS",
                    "semester": "S4",
                    "is_eligible": True,
                    "attendance_percentage": 88.5,
                }
            ]
        elif "select" in sql_str and "from exam_schedules" in sql_str:
            result.scalar.return_value = 1
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
            result.scalar.return_value = 1
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_exam_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_list_exam_seating(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/exams/seating")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "room_name" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_exam_seating(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.post(
                "/api/v1/exams/seating",
                json={
                    "room_name": "Auditorium Hall B",
                    "capacity": 80,
                    "assigned_invigilator_id": "FAC01",
                    "session_time": "FN (09:30 AM - 12:30 PM)",
                    "status": "draft",
                },
            )
            assert res.status_code == 201
            data = res.json()
            assert data["room_name"] == "Auditorium Hall B"
            assert data["capacity"] == 80
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_invigilators(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "admin-1", "role": "admin"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/exams/invigilators")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert "department" in data[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_hall_tickets(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_user] = lambda: {"id": "student-1", "role": "student"}
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            res = await ac.get("/api/v1/exams/hall-tickets")
            assert res.status_code == 200
            data = res.json()
            assert isinstance(data, list)
            assert len(data) > 0
            assert data[0]["is_eligible"] is True
    finally:
        app.dependency_overrides.clear()
