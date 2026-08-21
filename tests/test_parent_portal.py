from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause
from app.core.database import get_db
from services.app.main import app


def build_db_execute_mock():
    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "from students where upper(id) = :sid" in sql_str:
            sid = params.get("sid", "").upper()
            if sid in ("22CS1A0541", "211FA04001"):
                result.mappings().first.return_value = {
                    "id": sid,
                    "name": "D. Ananya" if sid == "22CS1A0541" else "B. Student",
                    "department": "CSE",
                    "year": 4,
                    "section": "A",
                }
            else:
                result.mappings().first.return_value = None
        elif "count(*) as total_conducted" in sql_str:
            result.mappings().first.return_value = {
                "total_conducted": 40,
                "total_attended": 33,
            }
        elif "from subjects s" in sql_str:
            result.mappings().all.return_value = [
                {
                    "subject_code": "CS301",
                    "subject_name": "Formal Languages & Automata",
                    "total": 44,
                    "attended": 38,
                }
            ]
        elif "from attendance_records ar" in sql_str:
            result.mappings().all.return_value = [
                {
                    "date": "2026-07-10",
                    "period": 3,
                    "subject_name": "Web Technologies Lab",
                }
            ]
        else:
            result.mappings().first.return_value = None
            result.mappings().all.return_value = []
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_execute_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_parent_portal_login_and_access_flow(mock_db_session):
    app.dependency_overrides[get_db] = lambda: mock_db_session
    with patch(
        "app.api.routers.student_portal.parent_portal_routes.is_token_blacklisted",
        AsyncMock(return_value=False),
    ), patch(
        "app.core.security.is_token_blacklisted",
        AsyncMock(return_value=False),
    ):
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                # 1. Invalid student ID -> 401
                res = await ac.post(
                    "/api/v1/parent/login",
                    json={"student_id": "UNKNOWN999", "phone": "9999999999"},
                )
                assert res.status_code == 401

                # 2. Valid student ID -> 200
                res = await ac.post(
                    "/api/v1/parent/login",
                    json={"student_id": "22CS1A0541", "phone": "9876543210"},
                )
                assert res.status_code == 200
                data = res.json()
                assert data["status"] == "otp_sent"

                # 3. Invalid OTP code -> 401
                res = await ac.post(
                    "/api/v1/parent/login/verify",
                    json={"student_id": "22CS1A0541", "code": "000000"},
                )
                assert res.status_code == 401

                # 4. Valid OTP code -> 200 JWT token
                res = await ac.post(
                    "/api/v1/parent/login/verify",
                    json={"student_id": "22CS1A0541", "code": "123456"},
                )
                assert res.status_code == 200
                vdata = res.json()
                assert "access_token" in vdata
                token = vdata["access_token"]

                # 5. Access target child attendance -> 200
                headers = {"Authorization": f"Bearer {token}"}
                res = await ac.get(
                    "/api/v1/parent/student/22CS1A0541/attendance",
                    headers=headers,
                )
                assert res.status_code == 200
                summary = res.json()
                assert summary["student_id"] == "22CS1A0541"
                assert "overall_percentage" in summary

                # 6. Access another student's child attendance -> 403 Forbidden
                res = await ac.get(
                    "/api/v1/parent/student/211FA04001/attendance",
                    headers=headers,
                )
                assert res.status_code == 403
        finally:
            app.dependency_overrides.clear()
