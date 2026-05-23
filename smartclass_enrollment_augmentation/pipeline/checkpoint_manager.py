"""
SmartClass EAP — Checkpoint Manager

Saves and resumes pipeline state every N students so the batch can
recover from interruptions without re-processing already-enrolled students.

Checkpoint format:
    checkpoint.json — Processing metadata (last index, stats)
    checkpoint_index.bin — Partial FAISS index
    checkpoint_student_map.json — Partial student map
"""

import json
import logging
import os
from typing import Optional

import numpy as np

try:
    import faiss

    _FAISS_AVAILABLE = True
except ImportError:
    _FAISS_AVAILABLE = False

logger = logging.getLogger(__name__)


class CheckpointManager:
    """Manages pipeline checkpoints for crash recovery.

    Checkpoints are saved after fully completing a batch of N students
    (never mid-student) to ensure consistency. On resume, already-processed
    students are skipped.

    Checkpoint directory structure:
        <output_dir>/checkpoints/
        ├── checkpoint.json              # Processing state metadata
        ├── checkpoint_index.bin         # Partial FAISS index
        └── checkpoint_student_map.json  # Partial student map
    """

    CHECKPOINT_DIR_NAME = "checkpoints"
    META_FILENAME = "checkpoint.json"
    INDEX_FILENAME = "checkpoint_index.bin"
    MAP_FILENAME = "checkpoint_student_map.json"

    def __init__(self, output_dir: str, checkpoint_every: int = 500) -> None:
        """Initialize the checkpoint manager.

        Args:
            output_dir: Base output directory for the FAISS bundle.
            checkpoint_every: Save checkpoint every N students.
        """
        self.output_dir = output_dir
        self.checkpoint_every = checkpoint_every
        self._checkpoint_dir = os.path.join(output_dir, self.CHECKPOINT_DIR_NAME)

    def should_checkpoint(self, students_processed: int) -> bool:
        """Check if a checkpoint should be saved at this point.

        Args:
            students_processed: Total students processed so far.

        Returns:
            True if students_processed is a multiple of checkpoint_every.
        """
        return (
            students_processed > 0
            and students_processed % self.checkpoint_every == 0
        )

    def save_checkpoint(
        self,
        last_student_index: int,
        faiss_index: "faiss.IndexFlatIP",
        student_map: dict,
        stats: dict,
    ) -> None:
        """Save a pipeline checkpoint to disk.

        This is called after a full batch of N students completes.
        It writes the FAISS index, student map, and metadata atomically
        using write-to-temp-then-rename to avoid corruption on crash (Q-4).

        Args:
            last_student_index: Index of the last processed student in the
                               input CSV (0-based).
            faiss_index: Current state of the FAISS index.
            student_map: Current student_map dictionary.
            stats: Pipeline statistics dictionary.

        Raises:
            IOError: If checkpoint files cannot be written.
        """
        import tempfile

        try:
            os.makedirs(self._checkpoint_dir, exist_ok=True)

            # Write FAISS index (write to temp, then rename)
            index_path = os.path.join(self._checkpoint_dir, self.INDEX_FILENAME)
            fd_idx, tmp_idx = tempfile.mkstemp(dir=self._checkpoint_dir, suffix=".tmp")
            os.close(fd_idx)
            try:
                faiss.write_index(faiss_index, tmp_idx)
                os.replace(tmp_idx, index_path)
            except Exception:
                if os.path.isfile(tmp_idx):
                    os.unlink(tmp_idx)
                raise

            # Write student map (write to temp, then rename)
            map_path = os.path.join(self._checkpoint_dir, self.MAP_FILENAME)
            fd_map, tmp_map = tempfile.mkstemp(dir=self._checkpoint_dir, suffix=".tmp")
            try:
                with os.fdopen(fd_map, "w", encoding="utf-8") as f:
                    json.dump(student_map, f, ensure_ascii=False)
                os.replace(tmp_map, map_path)
            except Exception:
                if os.path.isfile(tmp_map):
                    os.unlink(tmp_map)
                raise

            # Write metadata LAST (its presence signals a valid checkpoint)
            meta = {
                "last_student_index": last_student_index,
                "stats": stats,
                "students_in_index": faiss_index.ntotal,
            }
            meta_path = os.path.join(self._checkpoint_dir, self.META_FILENAME)
            fd_meta, tmp_meta = tempfile.mkstemp(dir=self._checkpoint_dir, suffix=".tmp")
            try:
                with os.fdopen(fd_meta, "w", encoding="utf-8") as f:
                    json.dump(meta, f, indent=2)
                os.replace(tmp_meta, meta_path)
            except Exception:
                if os.path.isfile(tmp_meta):
                    os.unlink(tmp_meta)
                raise

            logger.info(
                "Checkpoint saved: %d students processed, index has %d entries",
                last_student_index + 1,
                faiss_index.ntotal,
            )
        except (IOError, OSError) as e:
            logger.error("Failed to save checkpoint: %s", e)
            raise IOError(f"Checkpoint save failed: {e}") from e

    def load_checkpoint(
        self,
    ) -> Optional[tuple[int, "faiss.IndexFlatIP", dict, dict]]:
        """Load a previously saved checkpoint if one exists.

        Returns:
            Tuple of (last_student_index, faiss_index, student_map, stats)
            if a valid checkpoint exists, or None if no checkpoint found.

        Raises:
            IOError: If checkpoint files exist but cannot be read.
        """
        meta_path = os.path.join(self._checkpoint_dir, self.META_FILENAME)

        if not os.path.isfile(meta_path):
            return None

        try:
            # Read metadata
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            # Read FAISS index
            index_path = os.path.join(self._checkpoint_dir, self.INDEX_FILENAME)
            if not os.path.isfile(index_path):
                logger.warning("Checkpoint metadata found but index missing")
                return None
            faiss_index = faiss.read_index(index_path)

            # Read student map
            map_path = os.path.join(self._checkpoint_dir, self.MAP_FILENAME)
            if not os.path.isfile(map_path):
                logger.warning("Checkpoint metadata found but student map missing")
                return None
            with open(map_path, "r", encoding="utf-8") as f:
                student_map = json.load(f)

            # Validate consistency
            expected_count = meta.get("students_in_index", 0)
            actual_count = faiss_index.ntotal
            if actual_count != expected_count:
                logger.warning(
                    "Checkpoint inconsistency: expected %d entries in index, "
                    "found %d. Starting fresh.",
                    expected_count,
                    actual_count,
                )
                return None

            logger.info(
                "Checkpoint loaded: resuming from student index %d "
                "(%d entries in index)",
                meta["last_student_index"],
                actual_count,
            )
            return (
                meta["last_student_index"],
                faiss_index,
                student_map,
                meta.get("stats", {}),
            )
        except (json.JSONDecodeError, KeyError, IOError) as e:
            logger.warning("Failed to load checkpoint: %s. Starting fresh.", e)
            return None

    def clear_checkpoint(self) -> None:
        """Remove checkpoint files after successful pipeline completion.

        Called when the full batch finishes so stale checkpoints don't
        interfere with future runs.
        """
        for filename in (self.META_FILENAME, self.INDEX_FILENAME, self.MAP_FILENAME):
            path = os.path.join(self._checkpoint_dir, filename)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError as e:
                    logger.warning("Failed to remove checkpoint file %s: %s", path, e)

        # Remove checkpoint directory if empty
        if os.path.isdir(self._checkpoint_dir):
            try:
                os.rmdir(self._checkpoint_dir)
            except OSError:
                pass  # Directory not empty, leave it

        logger.info("Checkpoint cleared")
