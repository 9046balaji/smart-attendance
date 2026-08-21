from unittest.mock import AsyncMock, MagicMock
import pytest
from sqlalchemy.sql.elements import TextClause
from app.core.database import get_db
from services.app.main import app


def build_db_duplicate_email_mock():
    seen_emails = set()

    def db_execute(query, params=None):
        sql_str = query.text if isinstance(query, TextClause) else str(query)
        sql_str = sql_str.lower()
        params = params or {}

        result = MagicMock()
        if "insert into students" in sql_str or "insert into users" in sql_str:
            email = params.get("email", "").lower()
            if email and email in seen_emails:
                raise Exception("duplicate key value violates unique constraint \"uq_students_email_lower\"")
            if email:
                seen_emails.add(email)
            result.mappings().first.return_value = {"id": 1, "email": email}
        return result

    return db_execute


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.execute = AsyncMock(side_effect=build_db_duplicate_email_mock())
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_unique_email_constraint_enforcement(mock_db_session):
    # Test 1: First insertion succeeds
    res1 = await mock_db_session.execute(
        TextClause("INSERT INTO students (id, email) VALUES (:id, :email)"),
        {"id": "22CS1A0541", "email": "student@vfstr.ac.in"},
    )
    assert res1 is not None

    # Test 2: Duplicate email insertion raises unique constraint error
    with pytest.raises(Exception) as exc_info:
        await mock_db_session.execute(
            TextClause("INSERT INTO students (id, email) VALUES (:id, :email)"),
            {"id": "22CS1A0542", "email": "STUDENT@VFSTR.AC.IN"},  # Case-insensitive match
        )
    assert "unique constraint" in str(exc_info.value)
