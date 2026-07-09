from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.core.database import get_db
from app.core.security import get_current_user
from httpx import ASGITransport, AsyncClient
from sqlalchemy.sql.elements import TextClause

from services.app.main import app


def build_db_execute_mock():
    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        
        result = MagicMock()
        if "count(*)" in sql_str:
            result.scalar.return_value = 1
        elif "select" in sql_str and "notification_log" in sql_str:
            result.fetchall.return_value = [
                {
                    "id": 1,
                    "student_id": "241FA18001",
                    "guardian_id": 10,
                    "notification_type": "sms",
                    "trigger_event": "warning_85",
                    "message_content": "Your ward's attendance has dropped below 85%.",
                    "sent_at": datetime.now(),
                    "delivery_status": "pending",
                    "provider_message_id": None,
                    "error_message": None
                }
            ]
        elif "students" in sql_str:
            result.fetchall.return_value = [("241FA18001",), ("241FA18002",)]
        return result
    return db_execute

@pytest.mark.asyncio
async def test_get_notifications():
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=build_db_execute_mock())

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "admin_user_id",
        "role": "admin",
        "username": "admin.bob",
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/notifications?channel=sms")
            
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["data"]) == 1
        assert data["data"][0]["student_id"] == "241FA18001"
    finally:
        app.dependency_overrides.clear()

@pytest.mark.asyncio
async def test_send_notifications_explicit_ids():
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=build_db_execute_mock())

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "admin_user_id",
        "role": "admin",
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = {
                "student_ids": ["241FA18001", "241FA18002"],
                "channel": "both",
                "message_type": "warning_85",
                "message": "Warning 85%"
            }
            response = await client.post("/api/v1/notifications/send", json=payload)
            
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        # 2 students * 2 channels (both) = 4 queued
        assert data["queued"] == 4
        
        # Verify db insert was called
        insert_calls = [
            call for call in mock_db.execute.call_args_list 
            if isinstance(call[0][0], TextClause) and "insert into notification_log" in call[0][0].text.lower()
        ]
        assert len(insert_calls) == 4
        
        # The first insert should be for SMS
        assert insert_calls[0][0][1]["channel"] == "sms"
        assert insert_calls[0][0][1]["student_id"] == "241FA18001"
        
        # The second should be for Email
        assert insert_calls[1][0][1]["channel"] == "email"
        assert insert_calls[1][0][1]["student_id"] == "241FA18001"
    finally:
        app.dependency_overrides.clear()

@pytest.mark.asyncio
async def test_send_notifications_by_department():
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=build_db_execute_mock())

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "admin_user_id",
        "role": "admin",
    }

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            payload = {
                "department": "CSE",
                "year": 2,
                "section": "A",
                "channel": "sms",
                "message_type": "critical_75",
                "message": "Below 75%"
            }
            response = await client.post("/api/v1/notifications/send", json=payload)
            
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        
        # Query mock returns 2 students
        # 2 students * 1 channel (sms) = 2 queued
        assert data["queued"] == 2
        
        # Check that we actually queried for students
        select_calls = [
            call for call in mock_db.execute.call_args_list 
            if isinstance(call[0][0], TextClause) and "select id from students" in call[0][0].text.lower()
        ]
        assert len(select_calls) == 1
        
        insert_calls = [
            call for call in mock_db.execute.call_args_list 
            if isinstance(call[0][0], TextClause) and "insert into notification_log" in call[0][0].text.lower()
        ]
        assert len(insert_calls) == 2
    finally:
        app.dependency_overrides.clear()

@pytest.mark.asyncio
async def test_get_sms_credits():
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "admin_user_id",
        "role": "admin",
    }
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/notifications/sms-credits")
            
        assert response.status_code == 200
        data = response.json()
        assert data["credits"] == 5000
    finally:
        app.dependency_overrides.clear()
