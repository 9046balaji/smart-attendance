import pytest
from unittest.mock import AsyncMock, MagicMock
from httpx import ASGITransport, AsyncClient
from services.app.main import app
from app.core.database import get_db
from app.core.security import get_current_user, decode_token, is_token_blacklisted
from app.api.routers.student_portal.student_portal_routes import get_current_student
from sqlalchemy.sql.elements import TextClause

def build_db_execute_mock():
    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        
        result = MagicMock()
        if "insert into mooc_enrollments" in sql_str:
            result.mappings().first.return_value = {
                "id": 1,
                "student_id": params["student_id"],
                "course_name": params["course_name"],
                "platform": params["platform"],
                "course_code": params["course_code"],
                "credits": params["credits"],
                "enrollment_date": params["enrollment_date"],
                "semester": params["semester"],
                "academic_year": params["academic_year"],
            }
        elif "select * from mooc_enrollments" in sql_str:
            result.mappings().all.return_value = [
                {
                    "id": 1,
                    "student_id": params["sid"],
                    "course_name": "Introduction to AI",
                    "platform": "Swayam",
                    "course_code": "CS101",
                    "credits": 3,
                    "enrollment_date": "2026-01-01",
                    "semester": 5,
                    "academic_year": "2025-2026",
                }
            ]
        return result
    return db_execute

@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_execute_mock())
    session.commit = AsyncMock()
    return session

@pytest.mark.asyncio
async def test_student_mooc_history(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_student] = lambda: {
        "id": "241FA18001",
        "name": "Alice",
        "is_active": True
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/student/mooc")
            
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["course_name"] == "Introduction to AI"
        assert data[0]["student_id"] == "241FA18001"
    finally:
        app.dependency_overrides.clear()

@pytest.mark.asyncio
async def test_student_mooc_enroll(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    app.dependency_overrides[get_current_student] = lambda: {
        "id": "241FA18001",
        "name": "Alice",
        "is_active": True
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = {
                "course_name": "Machine Learning",
                "platform": "NPTEL",
                "credits": 4
            }
            response = await client.post("/api/v1/student/mooc/enroll", json=payload)
            
        assert response.status_code == 201
        data = response.json()
        assert data["student_id"] == "241FA18001"
        assert data["course_name"] == "Machine Learning"
        assert data["platform"] == "NPTEL"
        assert data["credits"] == 4
    finally:
        app.dependency_overrides.clear()
