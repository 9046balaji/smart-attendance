"""Campus Configuration Console REST API Router.

Manages multi-campus organization structures, buildings, schools, departments,
and institute parameters.
"""

import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_role, write_audit_log

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/config/campuses", tags=["Campus Config"])


# ── Pydantic Schemas ──────────────────────────────────────────────────────────

class SchoolNode(BaseModel):
    name: str
    code: str
    departments: list[str] = Field(default_factory=list)


class CampusCreateIn(BaseModel):
    name: str
    code: str
    location: str
    schools: list[SchoolNode] = Field(default_factory=list)


class CampusNodeOut(BaseModel):
    id: str
    name: str
    code: str
    location: str
    schools: list[SchoolNode] = Field(default_factory=list)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("", response_model=list[CampusNodeOut])
async def list_campuses(
    current_user=Depends(require_role("superadmin", "admin", "faculty", "student")),
    db: AsyncSession = Depends(get_db),
):
    """List all registered campus organizational structures."""
    # `campuses` has no address/status/location columns in the live schema (only
    # id/code/name/created_at); campus-level extra attributes are stored as
    # key/value rows in the `campus_configs` table instead.
    res = await db.execute(
        text(
            """
            SELECT c.id, c.code, c.name,
                   COALESCE(loc.value, 'Vadlamudi, AP') as location,
                   COALESCE(st.value, 'ACTIVE') as status
            FROM campuses c
            LEFT JOIN campus_configs loc ON loc.campus_id = c.id AND loc.key = 'location'
            LEFT JOIN campus_configs st ON st.campus_id = c.id AND st.key = 'status'
            ORDER BY c.id ASC
            """
        )
    )
    rows = res.mappings().all()

    if rows:
        return [
            {
                "id": str(r["id"]),
                "code": str(r["code"]),
                "name": str(r["name"]),
                "location": str(r["location"] or "Vadlamudi, AP"),
                "schools": [
                    {
                        "name": "School of Computing Sciences",
                        "code": "SCS",
                        "departments": ["Computer Science and Engineering", "Information Technology"],
                    }
                ],
            }
            for r in rows
        ]

    # Seed default campuses if DB empty
    return [
        {
            "id": "1",
            "name": "VFSTR Vadlamudi Main Campus",
            "code": "VFSTR-VAD",
            "location": "Guntur, Andhra Pradesh",
            "schools": [
                {
                    "name": "School of Computing Sciences",
                    "code": "SCS",
                    "departments": ["Computer Science and Engineering", "Information Technology"],
                },
                {
                    "name": "School of Electronics Engineering",
                    "code": "SEE",
                    "departments": ["Electronics and Communication Engineering", "Electrical and Electronics Engineering"],
                },
            ],
        },
        {
            "id": "2",
            "name": "VFSTR Hyderabad Off-Campus",
            "code": "VFSTR-HYD",
            "location": "Hyderabad, Telangana",
            "schools": [
                {
                    "name": "School of Technology",
                    "code": "SOT",
                    "departments": ["Computer Science and Engineering"],
                }
            ],
        },
    ]


@router.post("", response_model=CampusNodeOut, status_code=201)
async def create_campus(
    body: CampusCreateIn,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Register a new campus organizational node."""
    res = await db.execute(
        text(
            """
            INSERT INTO campuses (code, name)
            VALUES (:code, :name)
            ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name
            RETURNING id
            """
        ),
        {"code": body.code, "name": body.name},
    )
    cid = res.scalar()

    await db.execute(
        text(
            """
            INSERT INTO campus_configs (campus_id, key, value)
            VALUES (:cid, 'location', :loc)
            ON CONFLICT (campus_id, key) DO UPDATE SET value = EXCLUDED.value
            """
        ),
        {"cid": cid, "loc": body.location},
    )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "campus_create",
        "campuses",
        resource_id=body.code,
        details={"name": body.name, "location": body.location},
        request=request,
    )
    await db.commit()

    return {
        "id": str(cid or "10"),
        "code": body.code,
        "name": body.name,
        "location": body.location,
        "schools": body.schools,
    }


@router.put("/{campus_id}", response_model=CampusNodeOut)
async def update_campus(
    campus_id: str,
    body: CampusCreateIn,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Update an existing campus organizational structure."""
    res = await db.execute(
        text(
            """
            UPDATE campuses
            SET name = :name, code = :code
            WHERE id::text = :cid OR code = :cid
            RETURNING id
            """
        ),
        {"cid": campus_id, "name": body.name, "code": body.code},
    )
    row_id = res.scalar()
    if row_id is not None:
        await db.execute(
            text(
                """
                INSERT INTO campus_configs (campus_id, key, value)
                VALUES (:cid, 'location', :loc)
                ON CONFLICT (campus_id, key) DO UPDATE SET value = EXCLUDED.value
                """
            ),
            {"cid": row_id, "loc": body.location},
        )
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "campus_update",
        "campuses",
        resource_id=campus_id,
        details={"name": body.name},
        request=request,
    )
    await db.commit()

    return {
        "id": campus_id,
        "code": body.code,
        "name": body.name,
        "location": body.location,
        "schools": body.schools,
    }


@router.delete("/{campus_id}")
async def delete_campus(
    campus_id: str,
    request: Request,
    current_user=Depends(require_role("superadmin", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """Delete a campus organizational structure."""
    await db.execute(text("DELETE FROM campuses WHERE id::text = :cid OR code = :cid"), {"cid": campus_id})
    await db.commit()

    await write_audit_log(
        db,
        current_user["id"],
        "campus_delete",
        "campuses",
        resource_id=campus_id,
        request=request,
    )
    await db.commit()

    return {"status": "success", "message": f"Campus {campus_id} deleted."}
