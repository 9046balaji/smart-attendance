"""
Centralized SQLAlchemy MetaData registry for Alembic target_metadata and schema reflection.
"""

from sqlalchemy import MetaData

# Central MetaData instance used by Alembic for autogenerate drift detection
metadata = MetaData()
