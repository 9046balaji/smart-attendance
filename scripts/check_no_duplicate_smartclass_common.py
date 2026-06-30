"""
CI Guard: Detect duplicate smartclass_common directories.

Run this script in CI (e.g., as a pre-commit hook or pytest fixture) to
ensure only ONE canonical copy of smartclass_common exists in the repo.

Usage:
    python scripts/check_no_duplicate_smartclass_common.py
    (exits with code 1 and prints offending paths if duplicates found)
"""

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
CANONICAL = REPO_ROOT / "smartclass_common"
FORBIDDEN_NAMES = {"smartclass_common"}


def find_duplicates():
    duplicates = []
    for dirpath, dirnames, _ in os.walk(REPO_ROOT):
        path = Path(dirpath)
        # If we're inside the canonical directory, don't descend further
        if path == CANONICAL or CANONICAL in path.parents:
            dirnames.clear()
            continue
        # Skip hidden dirs
        if any(p.name.startswith(".") for p in [path] + list(path.parents)):
            continue
        for name in list(dirnames):
            if name in FORBIDDEN_NAMES:
                full = path / name
                # Skip the canonical location itself
                if full.resolve() == CANONICAL.resolve():
                    continue
                duplicates.append(full)
                dirnames.remove(name)  # don't recurse into duplicates
    return duplicates




if __name__ == "__main__":
    duplicates = find_duplicates()
    if duplicates:
        print("ERROR: Duplicate smartclass_common directories found!")
        print("The canonical copy is at:", CANONICAL)
        print("Offending duplicates (DELETE THESE):")
        for d in duplicates:
            print(f"  - {d}")
        sys.exit(1)
    else:
        print("OK: Only one smartclass_common directory found at canonical location.")
        sys.exit(0)
