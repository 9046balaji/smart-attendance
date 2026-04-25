"""
Bridge module: re-exports align_face from the shared edge-node src package.

Both section_attendance_routes and section_enrollment_routes import
    from ..face_align import align_face
This file satisfies that import by finding src/ relative to the project root.
"""

import sys
from pathlib import Path

# Ensure the project root (which contains src/) is on the path
# Flexible project root resolution (works for both local and Docker)
_this_file = Path(__file__).resolve()
_PROJECT_ROOT = _this_file.parent
for _ in range(5):
    if (_PROJECT_ROOT / "src").exists() or (_PROJECT_ROOT / "app").exists():
        if (_PROJECT_ROOT / "src").exists():
             break
    _PROJECT_ROOT = _PROJECT_ROOT.parent

if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
_SRC_ROOT = _PROJECT_ROOT / "src"
if _SRC_ROOT.exists() and str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from src.face_align import align_face  # noqa: E402

__all__ = ["align_face"]
