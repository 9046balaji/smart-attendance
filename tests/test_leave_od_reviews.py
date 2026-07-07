import pytest
import math
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import ASGITransport, AsyncClient
from services.app.main import app
from app.core.database import get_db
from app.core.security import get_current_user
from sqlalchemy.sql.elements import TextClause

# Helper function to mock db.execute dynamically based on SQL query content
def build_db_execute_mock(initial_status="pending"):
    state = {"status": initial_status}
    
    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        
        # If it is an update on od_requests, update our mock database state
        if "update od_requests" in sql_str:
            if "status = 'faculty_approved'" in sql_str:
                state["status"] = "faculty_approved"
            elif "status = 'hod_approved'" in sql_str:
                state["status"] = "hod_approved"
            elif "status = 'rejected'" in sql_str:
                state["status"] = "rejected"
        
        result = MagicMock()
        if "condonation_requests" in sql_str:
            if "student_id" in sql_str and "subject_id" in sql_str and "select" in sql_str and "reason" not in sql_str:
                # Query in review_condonation to get target student
                result.mappings.return_value.first.return_value = {
                    "student_id": "241FA18001",
                    "subject_id": 5
                }
            else:
                # SELECT id FROM condonation_requests and final SELECT *
                result.mappings.return_value.first.return_value = {
                    "id": 456,
                    "student_id": "241FA18001",
                    "subject_id": 5,
                    "reason": "Medical leave due to dengue fever and hospitalization",
                    "hod_decision": "approved",
                    "sessions_condoned": 2
                }
        elif "students" in sql_str:
            if "department_id" in sql_str and "year" in sql_str and "section" in sql_str:
                # Query inside get_student_subject_summary to get student metadata
                result.mappings.return_value.first.return_value = {
                    "department_id": 1,
                    "year": 2,
                    "section": "A"
                }
        elif "od_requests" in sql_str:
            # SELECT * FROM od_requests WHERE id = :oid inside approve_od_request
            result.mappings.return_value.first.return_value = {
                "id": 123,
                "student_id": "241FA18001",
                "session_ids": ["f80092f0-1011-1213-1415-161718192021"],
                "reason": "Attending college technical symposium representing department",
                "event_name": "Hackathon 2026",
                "status": state["status"],
            }
        
        # Check if it is the bulk calculator stats query
        if "total_sessions" in sql_str or "attended_sessions" in sql_str:
            # _bulk_section_stats inside calculator
            # Returns total_sessions and attended_sessions
            result.mappings.return_value.all.return_value = [
                {
                    "student_id": "241FA18001",
                    "student_name": "Alice",
                    "subject_id": 5,
                    "subject_code": "CS301",
                    "subject_name": "DSA",
                    "session_type": "L",
                    "total_sessions": 20,
                    "attended_sessions": 13
                }
            ]
        return result
    return db_execute


@pytest.fixture
def mock_db():
    db = AsyncMock()
    db.commit = AsyncMock()
    return db


@pytest.mark.asyncio
async def test_od_review_success_approved_faculty(mock_db) -> None:
    # Set up dynamic query mock
    mock_db.execute = AsyncMock(side_effect=build_db_execute_mock(initial_status="pending"))

    # Override dependencies
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "faculty_user_id",
        "role": "faculty",
        "username": "faculty.alice",
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/od-requests/123/review",
                json={"status": "approved", "review_note": "Looks good to me"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == 123
        assert data["status"] == "faculty_approved"

        # Verify DB updates executed status
        update_calls = [
            call[0][0].text for call in mock_db.execute.call_args_list 
            if isinstance(call[0][0], TextClause) and "update od_requests" in call[0][0].text.lower()
        ]
        assert len(update_calls) == 1
        assert "status = 'faculty_approved'" in update_calls[0]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_od_review_success_approved_admin(mock_db) -> None:
    # Set up dynamic query mock
    mock_db.execute = AsyncMock(side_effect=build_db_execute_mock(initial_status="faculty_approved"))

    # Override dependencies
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "admin_user_id",
        "role": "admin",
        "username": "admin.bob",
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/od-requests/123/review",
                json={"status": "approved"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "hod_approved"

        # Verify HOD approved updates occurred (update status + insert manual attendance)
        update_calls = [
            call[0][0].text for call in mock_db.execute.call_args_list 
            if isinstance(call[0][0], TextClause)
        ]
        status_updates = [sql for sql in update_calls if "update od_requests" in sql.lower()]
        attendance_inserts = [sql for sql in update_calls if "insert into attendance_records" in sql.lower()]
        
        assert len(status_updates) == 1
        assert "status = 'hod_approved'" in status_updates[0]
        assert len(attendance_inserts) == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_condonation_review_success_approved(mock_db) -> None:
    # Set up dynamic query mock
    mock_db.execute = AsyncMock(side_effect=build_db_execute_mock())

    # Override dependencies
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "admin_user_id",
        "role": "admin",
        "username": "admin.bob",
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/condonation-requests/456/review",
                json={"status": "approved", "hod_note": "Condoned shortfall"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["hod_decision"] == "approved"
        assert data["sessions_condoned"] == 2

        # Verify DB updates executed with 2 sessions condoned (shortfall calculated from 13/20 sessions)
        update_calls = [
            call[0] for call in mock_db.execute.call_args_list 
            if isinstance(call[0][0], TextClause) and "update condonation_requests" in call[0][0].text.lower()
        ]
        assert len(update_calls) == 1
        update_params = update_calls[0][1]
        assert update_params["condoned"] == 2
        assert update_params["decision"] == "approved"
        assert update_params["remarks"] == "Condoned shortfall"
    finally:
        app.dependency_overrides.clear()
