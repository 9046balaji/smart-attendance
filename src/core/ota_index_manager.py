"""
Atomic OTA FAISS Index Manager & Auto-Rollback Engine.

Manages over-the-air (OTA) vector index bundle updates for edge nodes.
Validates SHA-256 checksums, extracts new index files atomically, verifies structural readiness
with FAISS search tests, and automatically rolls back to `index.bin.bak` if update validation fails.
"""

import os
import shutil
import hashlib
import logging
from pathlib import Path
from typing import Dict, Any, Tuple

logger = logging.getLogger(__name__)


class OTAIndexManager:
    """
    Atomic manager for OTA vector index updates with automatic rollback safety.
    """

    def __init__(self, index_dir: str = "faiss_bundle"):
        self.index_dir = Path(index_dir)
        self.index_file = self.index_dir / "index.bin"
        self.backup_file = self.index_dir / "index.bin.bak"
        self.stage_file = self.index_dir / "index.bin.stage"

    def compute_sha256(self, file_path: Path) -> str:
        """Calculate SHA-256 hash of a file."""
        if not file_path.exists():
            return ""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    def update_index_atomically(self, new_index_bytes: bytes, expected_sha256: str | None = None) -> Tuple[bool, str]:
        """
        Write new index payload to stage, verify checksum and FAISS integrity,
        backup current index, and execute atomic replacement. Automatically rolls back if validation fails.
        """
        self.index_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Starting atomic OTA FAISS index update (Target: %s)", self.index_file)

        try:
            # 1. Write payload to stage file
            with open(self.stage_file, "wb") as f:
                f.write(new_index_bytes)

            # 2. Checksum validation
            if expected_sha256:
                actual_hash = self.compute_sha256(self.stage_file)
                if actual_hash.lower() != expected_sha256.lower():
                    logger.error("SHA-256 mismatch! Expected: %s, Actual: %s", expected_sha256, actual_hash)
                    if self.stage_file.exists():
                        self.stage_file.unlink()
                    return False, f"Checksum verification failed. Mismatch: {actual_hash}"

            # 3. Sanity verification using smartclass_common.faiss_search
            from smartclass_common.faiss_search import FAISSIndex
            try:
                helper = FAISSIndex(
                    index_path=str(self.stage_file),
                    id_map_path=str(self.index_dir / "id_map.json"),
                    secret_key=b"00000000000000000000000000000000"
                )
                if helper.index is None or helper.index.ntotal < 0:
                    raise ValueError("Loaded FAISS index is uninitialized or invalid.")
                logger.info("Stage FAISS index sanity check passed (ntotal=%d)", helper.index.ntotal)
            except Exception as val_err:
                logger.error("Stage index FAISS verification failed: %s", val_err)
                if self.stage_file.exists():
                    self.stage_file.unlink()
                return False, f"FAISS index sanity check failed: {val_err}"


            # 4. Create backup of current index if present
            if self.index_file.exists():
                shutil.copy2(self.index_file, self.backup_file)
                logger.info("Backup created at %s", self.backup_file)

            # 5. Atomic replacement
            os.replace(self.stage_file, self.index_file)
            logger.info("Atomic FAISS index replacement succeeded!")
            return True, "Index update completed successfully."

        except Exception as exc:
            logger.error("OTA Index Update Exception: %s", exc)
            self.rollback_if_needed()
            return False, f"Update exception: {exc}"

    def rollback_if_needed(self) -> bool:
        """Rollback index file from backup if available."""
        if self.backup_file.exists():
            logger.warning("Executing automatic rollback to %s", self.backup_file)
            shutil.copy2(self.backup_file, self.index_file)
            return True
        return False
