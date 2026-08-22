"""
Tests for the partial-bundle safety invariant.

Incremental enrollment only processes students absent from the Hub DB, so the
aggregator of a fresh process holds only those students. Reproduced on a live
system: a hub with 337 enrolled students plus 2 new ones produced a bundle
containing **2 students, 6 vectors** — while the run cheerfully printed
"FAISS bundle ready at". Deploying that fragment erases recognition for the
entire existing cohort.

These tests pin the two halves of the fix: the output is quarantined and
stamped undeployable, and the CLI refuses to let an operator drift into the
mistake without an explicit decision.
"""

import json
import os
import subprocess
import sys
from unittest.mock import MagicMock, patch

from pipeline.orchestrator import (
    PARTIAL_BUNDLE_MARKER,
    PARTIAL_BUNDLE_SUBDIR,
    EnrollmentOrchestrator,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ──────────────────────────────────────────────────────────────────────────────
# CLI: incremental demands an explicit compile-edge decision
# ──────────────────────────────────────────────────────────────────────────────


def _run_enroll(*args: str) -> subprocess.CompletedProcess:
    """Invoke enroll.py in a subprocess so argparse validation is exercised."""
    return subprocess.run(
        [sys.executable, "enroll.py", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )


class TestIncrementalRequiresExplicitDecision:
    def test_incremental_without_a_choice_is_rejected(self, tmp_path) -> None:
        r = _run_enroll("--mode", "incremental", "--input", "x.csv",
                        "--output", str(tmp_path))
        assert r.returncode != 0
        combined = r.stdout + r.stderr
        assert "never produces a deployable edge bundle" in combined

    def test_rejection_names_both_valid_answers(self, tmp_path) -> None:
        """The error must be actionable, not merely a refusal."""
        r = _run_enroll("--mode", "incremental", "--input", "x.csv",
                        "--output", str(tmp_path))
        combined = r.stdout + r.stderr
        assert "--compile-edge" in combined
        assert "--no-compile-edge" in combined

    def test_explicit_opt_out_passes_validation(self, tmp_path) -> None:
        """--no-compile-edge is a valid answer; it must not hit the guard."""
        r = _run_enroll("--mode", "incremental", "--input", "missing.csv",
                        "--output", str(tmp_path), "--no-compile-edge")
        combined = r.stdout + r.stderr
        assert "never produces a deployable edge bundle" not in combined
        # It should fail later, on the missing input file, not on the guard.
        assert "Input CSV not found" in combined

    def test_full_mode_is_unaffected(self, tmp_path) -> None:
        """Only incremental carries the invariant; full mode keeps its default."""
        r = _run_enroll("--mode", "full", "--input", "missing.csv",
                        "--output", str(tmp_path))
        combined = r.stdout + r.stderr
        assert "never produces a deployable edge bundle" not in combined
        assert "Input CSV not found" in combined


# ──────────────────────────────────────────────────────────────────────────────
# Orchestrator: incremental output is quarantined and stamped
# ──────────────────────────────────────────────────────────────────────────────


def _orchestrator(tmp_config):
    orch = EnrollmentOrchestrator(tmp_config)
    orch._db = None
    cvl = MagicMock()
    cvl.is_available.return_value = False
    orch.cvlface_validator = cvl
    return orch


def _empty_manifest_csv(tmp_path) -> str:
    p = tmp_path / "students.csv"
    p.write_text(
        "student_id,name,roll_number,branch,year,section,photo_path\n",
        encoding="utf-8",
    )
    return str(p)


@patch("pipeline.orchestrator.FacePreprocessor")
@patch("pipeline.orchestrator.IdentityValidator")
@patch("pipeline.orchestrator.CVLFaceValidator")
class TestPartialBundleQuarantine:
    def test_output_lands_in_partial_subdirectory(
        self, _cvl, _val, _pre, tmp_config, tmp_path
    ) -> None:
        orch = _orchestrator(tmp_config)
        out = tmp_path / "out"
        orch.enroll_batch_incremental(_empty_manifest_csv(tmp_path), str(out))
        assert (out / PARTIAL_BUNDLE_SUBDIR).is_dir()

    def test_marker_file_is_written(self, _cvl, _val, _pre, tmp_config, tmp_path) -> None:
        orch = _orchestrator(tmp_config)
        out = tmp_path / "out"
        orch.enroll_batch_incremental(_empty_manifest_csv(tmp_path), str(out))

        marker = out / PARTIAL_BUNDLE_SUBDIR / PARTIAL_BUNDLE_MARKER
        assert marker.is_file()
        text = marker.read_text(encoding="utf-8")
        assert "DO NOT DEPLOY" in text
        assert "compile_edge.py" in text, "marker must name the recovery command"

    def test_manifest_is_flagged_not_deployable(
        self, _cvl, _val, _pre, tmp_config, tmp_path
    ) -> None:
        orch = _orchestrator(tmp_config)
        out = tmp_path / "out"
        orch.enroll_batch_incremental(_empty_manifest_csv(tmp_path), str(out))

        manifest_path = out / PARTIAL_BUNDLE_SUBDIR / "bundle_manifest.json"
        assert manifest_path.is_file()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        # Deliberately top-level rather than nested under pipeline_provenance:
        # a consumer must trip over this without knowing the provenance schema.
        assert manifest["partial"] is True
        assert manifest["deployable"] is False
        assert "compile_edge" in manifest["reason"]

    def test_full_run_is_not_flagged_partial(
        self, _cvl, _val, _pre, tmp_config
    ) -> None:
        """A full-cohort bundle must never carry the partial flag."""
        orch = _orchestrator(tmp_config)
        prov = orch.build_provenance()
        assert "partial" not in prov
        assert "deployable" not in prov

    def test_partial_flag_is_scoped_to_incremental(
        self, _cvl, _val, _pre, tmp_config, tmp_path
    ) -> None:
        """Provenance gains the flag only once incremental mode sets it."""
        orch = _orchestrator(tmp_config)
        assert orch._partial_bundle is False

        out = tmp_path / "out"
        orch.enroll_batch_incremental(_empty_manifest_csv(tmp_path), str(out))
        assert orch._partial_bundle is True
        assert orch.build_provenance()["partial"] is True


def test_partial_constants_are_distinctive() -> None:
    """The names an operator sees must be unmistakable at a glance."""
    assert "DO_NOT_DEPLOY" in PARTIAL_BUNDLE_MARKER
    assert PARTIAL_BUNDLE_SUBDIR == "partial_bundle"
