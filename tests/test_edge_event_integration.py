import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date, time
from decimal import Decimal
from sqlalchemy import text
from services.app.api.routers.attendance.webhook_routes import resolve_session_uuid
from services.app.services.attendance.calculator import AttendanceCalculator
from services.app.services.attendance.summary import _SUMMARY_SQL

@pytest.mark.asyncio
async def test_resolve_session_uuid_already_uuid() -> None:
    db = AsyncMock()
    # Test valid UUID
    uuid_str = "d3b07384-d113-4e4c-a131-274518a683c1"
    resolved = await resolve_session_uuid(db, uuid_str, "A101", "EDGE-A101")
    assert resolved == uuid_str
    # db execute should not have been called since it's already a UUID
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_resolve_session_uuid_free_run_new() -> None:
    db = AsyncMock()
    db.commit = AsyncMock()
    
    # 1st execute: select returns None (no free run session yet)
    select_res = MagicMock()
    select_res.first.return_value = None
    
    # 2nd execute: insert returns the new UUID
    insert_res = MagicMock()
    insert_res.scalar.return_value = "d3b07384-d113-4e4c-a131-274518a683c2"
    
    db.execute = AsyncMock(side_effect=[select_res, insert_res])
    
    resolved = await resolve_session_uuid(db, "free_run_2026-07-06", "A101", "EDGE-A101")
    assert resolved == "d3b07384-d113-4e4c-a131-274518a683c2"
    assert db.execute.call_count == 2
    db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_resolve_session_uuid_custom_format_exists() -> None:
    db = AsyncMock()
    
    # select returns the existing session UUID
    select_res = MagicMock()
    select_res.first.return_value = ("d3b07384-d113-4e4c-a131-274518a683c3",)
    db.execute = AsyncMock(return_value=select_res)
    
    session_id_str = "CSE-3-A_OS_2026-07-06T09:00"
    resolved = await resolve_session_uuid(db, session_id_str, "A101", "EDGE-A101")
    assert resolved == "d3b07384-d113-4e4c-a131-274518a683c3"
    db.execute.assert_called_once()


@pytest.mark.asyncio
async def test_resolve_session_uuid_custom_format_new() -> None:
    db = AsyncMock()
    db.commit = AsyncMock()
    
    # 1st execute: select returns None
    select_res = MagicMock()
    select_res.first.return_value = None
    
    # 2nd execute: insert returns the dynamically created session UUID
    insert_res = MagicMock()
    insert_res.scalar.return_value = "d3b07384-d113-4e4c-a131-274518a683c4"
    
    db.execute = AsyncMock(side_effect=[select_res, insert_res])
    
    session_id_str = "CSE-3-A_OS_2026-07-06T09:00"
    resolved = await resolve_session_uuid(db, session_id_str, "A101", "EDGE-A101")
    assert resolved == "d3b07384-d113-4e4c-a131-274518a683c4"
    assert db.execute.call_count == 2
    db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_calculator_no_double_counting_logic() -> None:
    db = AsyncMock()
    
    # 1. Student detail row
    student_res = MagicMock()
    student_res.mappings.return_value.first.return_value = {
        "department_id": 1,
        "year": 3,
        "section": "A",
    }
    
    # 2. Bulk section stats rows
    stats_res = MagicMock()
    stats_res.mappings.return_value.all.return_value = [
        # Two sessions conducted. Bob was present for both (one standard 'present', one 'od_present')
        {
            "student_id": "241FA18002",
            "student_name": "Bob",
            "subject_id": 5,
            "subject_code": "CS301",
            "subject_name": "DSA",
            "session_type": "L",
            "total_sessions": 2,
            "attended_sessions": 2,  # Already includes the od_present record from DB query
        }
    ]
    
    # 3. Condonation requests query
    cond_res = MagicMock()
    cond_res.mappings.return_value.first.return_value = {"condoned": 0}
    
    db.execute = AsyncMock(side_effect=[student_res, stats_res, cond_res])
    
    calculator = AttendanceCalculator(db)
    summary = await calculator.get_student_subject_summary(
        student_id="241FA18002",
        subject_id=5,
        include_od=True,
        include_condonation=True
    )
    
    # Verify overall percentage is calculated correctly and is not double counted
    assert summary.total_sessions == 2
    assert summary.total_attended == 2
    assert summary.overall_percentage == Decimal("100.00")
    assert summary.effective_percentage == Decimal("100.00")


def test_summary_sql_contains_lateral_entry_condition() -> None:
    # Verify that the _SUMMARY_SQL query has the lateral entry join logic
    sql_text = _SUMMARY_SQL.text
    assert "is_lateral_entry" in sql_text
    assert "enrollment_date" in sql_text


@pytest.mark.asyncio
async def test_create_sessions_from_timetable_structure() -> None:
    from services.app.services.timetable.timetable import create_sessions_from_timetable
    
    db = AsyncMock()
    
    # 1. Mock select query returning 1 slot
    select_res = MagicMock()
    select_res.mappings.return_value.all.return_value = [
        {
            "id": 999,
            "department": "CSE",
            "year": 3,
            "section": "A",
            "subject_name": "Operating Systems",
            "start_time": time(9, 0),
            "room_id": "A101",
            "department_id": 10,
            "subject_id": 20,
            "faculty_id": "d3b07384-d113-4e4c-a131-274518a683a1",
            "room_id_fk": 5,
            "session_type": "L",
            "campus_id": 2,
        }
    ]
    
    # 2. Mock insert query returning new session ID
    insert_res = MagicMock()
    insert_res.scalar.return_value = "d3b07384-d113-4e4c-a131-274518a683a2"
    
    # 3. Mock total slots query returning count
    total_res = MagicMock()
    total_res.scalar.return_value = 1
    
    db.execute = AsyncMock(side_effect=[select_res, insert_res, total_res])
    
    res = await create_sessions_from_timetable(
        db,
        target_date=date(2026, 7, 6),
        department="CSE",
        year=3,
        section="A"
    )
    
    assert res.sessions_created == 1
    assert res.sessions_skipped == 0
    assert len(res.details) == 1
    
    # Verify that the INSERT query was executed with all the new Phase 2 keys
    insert_call_args = db.execute.call_args_list[1]
    sql_text = insert_call_args[0][0].text.lower()
    
    assert "department_id" in sql_text
    assert "session_date" in sql_text
    assert "subject_id" in sql_text
    assert "faculty_id" in sql_text
    assert "session_type" in sql_text
    
    # Verify the values passed in params
    params = insert_call_args[0][1]
    assert params["dept_id"] == 10
    assert params["yr"] == 3
    assert params["sec"] == "A"
    assert params["sd"] == date(2026, 7, 6)
    assert params["stype"] == "L"
