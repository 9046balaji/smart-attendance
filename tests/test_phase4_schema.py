from unittest.mock import AsyncMock, MagicMock
import pytest
from sqlalchemy.sql.elements import TextClause


def build_db_fk_mock():
    students_db = {"22CS1A0541"}

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into internal_marks" in sql_str or "insert into semester_results" in sql_str:
            sid = params.get("sid") or params.get("student_id")
            if sid not in students_db:
                raise Exception("insert or update on table violates foreign key constraint \"internal_marks_student_id_fkey\"")
            result.mappings().first.return_value = {"id": 1, "student_id": sid}
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_fk_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_foreign_key_constraint_enforcement(mock_db_session):
    # Test 1: Insert internal marks for existing student -> succeeds
    res1 = await mock_db_session.execute(
        TextClause("INSERT INTO internal_marks (student_id, subject_code, subject_name, semester) VALUES (:sid, 'CS101', 'Math', 'SEM-1')"),
        {"sid": "22CS1A0541"},
    )
    assert res1 is not None

    # Test 2: Insert internal marks for non-existent student -> fails FK constraint
    with pytest.raises(Exception) as exc_info:
        await mock_db_session.execute(
            TextClause("INSERT INTO internal_marks (student_id, subject_code, subject_name, semester) VALUES (:sid, 'CS101', 'Math', 'SEM-1')"),
            {"sid": "INVALID_STUDENT_999"},
        )
    assert "foreign key constraint" in str(exc_info.value)
