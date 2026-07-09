"""
Agent Input Validators — security guards for tool parameters.

Provides path traversal protection and input sanitization utilities
that should be called by any agent tool accepting filesystem paths,
preventing the LLM from reading or writing files outside the allowed
data directories.
"""

import os
import re
import logging
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

_ALLOWED_ROOTS: Optional[List[Path]] = None


def get_allowed_roots() -> List[Path]:
    """
    Return the list of resolved filesystem roots that tools are
    permitted to access.  Defaults to ``data/`` relative to CWD,
    but can be extended via the ``DATA_DIR`` environment variable.
    """
    global _ALLOWED_ROOTS
    if _ALLOWED_ROOTS is None:
        roots = []
        data_dir = os.environ.get("DATA_DIR", "data")
        roots.append(Path(data_dir).resolve())
        # Also allow temp processing directories if configured
        tmp_dir = os.environ.get("AGENT_TMP_DIR")
        if tmp_dir:
            roots.append(Path(tmp_dir).resolve())
        _ALLOWED_ROOTS = roots
    return _ALLOWED_ROOTS


def validate_safe_path(path_str: str, context: str = "file") -> Path:
    """
    Ensure a path is within allowed data directories.

    Parameters
    ----------
    path_str : str
        The raw path string (possibly from LLM output).
    context : str
        Human-readable label for error messages (e.g. "CSV file", "photo").

    Returns
    -------
    Path
        The resolved, validated path.

    Raises
    ------
    ValueError
        If the path escapes the sandbox or is malformed.
    """
    if not path_str or not path_str.strip():
        raise ValueError(f"Empty {context} path provided")

    # Block obvious shell injection patterns
    if any(c in path_str for c in [";", "|", "&", "`", "$", "\n"]):
        raise ValueError(
            f"Invalid characters detected in {context} path: '{path_str}'"
        )

    try:
        resolved = Path(path_str).resolve()
    except Exception:
        raise ValueError(f"Invalid {context} path: '{path_str}'")

    for root in get_allowed_roots():
        try:
            if str(resolved).startswith(str(root)):
                return resolved
        except Exception:
            continue

    raise ValueError(
        f"Path traversal blocked: '{path_str}' is outside allowed "
        f"directories {[str(r) for r in get_allowed_roots()]}"
    )


def sanitize_string_input(value: str, max_length: int = 1024) -> str:
    """
    Sanitize a free-form string input from the LLM.

    - Strips leading/trailing whitespace
    - Removes null bytes
    - Truncates to max_length
    """
    if not isinstance(value, str):
        return str(value)[:max_length]
    value = value.strip().replace("\x00", "")
    return value[:max_length]
