"""
seed_vfstr_data.py - Seed VFSTR Phase 1 reference data.

Populates:
  1. Two campuses: Guntur Main (GNT), Hyderabad Kondapur (HYD)
  2. All 18 departments from BRANCH_CODES, linked to Guntur campus
  3. System admin user (superadmin)

Usage:
    cd services/api
    python -m scripts.seed_vfstr_data

Requires DATABASE_URL and JWT_SECRET_KEY env vars (or .env file).
"""

import asyncio
import logging
import os
import sys

# Ensure the service package is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Import constants from the app package
from app.core.constants import BRANCH_CODES

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Configuration ────────────────────────────────────────────────────────────

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://sc_user:sc_password_change_in_prod@localhost:5432/smartclass",
)


async def seed():
    engine = create_async_engine(DATABASE_URL)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        # ── 1. Campuses ──────────────────────────────────────────────────
        campuses = [
            {"code": "GNT", "name": "Guntur Main"},
            {"code": "HYD", "name": "Hyderabad Kondapur"},
        ]
        for c in campuses:
            await db.execute(
                text("""
                    INSERT INTO campuses (name, code)
                    VALUES (:name, :code)
                    ON CONFLICT (code) DO NOTHING
                """),
                c,
            )
            logger.info("Campus: %s (%s)", c["name"], c["code"])

        # Get Guntur campus ID for department FK
        gnt_result = await db.execute(
            text("SELECT id FROM campuses WHERE code = 'GNT'")
        )
        gnt_id = gnt_result.scalar()

        # ── 2. Departments ───────────────────────────────────────────────
        for code, info in BRANCH_CODES.items():
            await db.execute(
                text("""
                    INSERT INTO departments (campus_id, school_name, name, code)
                    VALUES (:campus_id, :school, :name, :code)
                    ON CONFLICT (code) DO NOTHING
                """),
                {
                    "campus_id": gnt_id,
                    "school": info["school"],
                    "name": info["name"],
                    "code": code,
                },
            )
            logger.info("Department: %s - %s (%s)", info["school"], info["name"], code)

        # ── 3. Superadmin user ───────────────────────────────────────────
        # Check if superadmin exists (it's created in init.sql too)
        existing = await db.execute(
            text("SELECT id FROM users WHERE username = 'admin'")
        )
        if not existing.first():
            # Argon2id hash of "Admin@VFSTR#2026"
            # This is a placeholder - MUST be changed on first login
            from pwdlib import PasswordHash
            pwd_ctx = PasswordHash.recommended()
            admin_hash = pwd_ctx.hash("Admin@VFSTR#2026")

            await db.execute(
                text("""
                    INSERT INTO users (username, email, full_name, hashed_pwd, role, department)
                    VALUES ('admin', 'admin@vfstr.ac.in', 'System Administrator',
                            :pwd, 'superadmin', NULL)
                    ON CONFLICT (username) DO NOTHING
                """),
                {"pwd": admin_hash},
            )
            logger.info("Created superadmin user: admin")
        else:
            logger.info("Superadmin user 'admin' already exists")

        await db.commit()
        logger.info("Seed data complete.")

    await engine.dispose()


def main():
    asyncio.run(seed())


if __name__ == "__main__":
    main()
