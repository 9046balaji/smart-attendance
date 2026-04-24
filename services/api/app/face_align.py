"""
Bridge module: re-exports align_face from the shared edge-node src package.

Both section_attendance_routes and section_enrollment_routes import
    from ..face_align import align_face
This file satisfies that import by finding src/ relative to the project root.
"""

import sys
from pathlib import Path

# Ensure the project root (which contains src/) is on the path
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.face_align import align_face  # noqa: E402

__all__ = ["align_face"]
