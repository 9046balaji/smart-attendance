"""
Tests for pipeline stage-activation reporting and the fail-loud guard.

Several stages (MediaPipe pose synthesis, the quality guardrail, the CVLFace
secondary validator, the classroom compositor) disable themselves on a caught
exception and only emit a startup warning. Enrollment then proceeds from a
reduced augmentation set while still reporting success. These tests pin the
behaviour that makes that state visible and, by default, fatal.
"""

import pytest
from pipeline.orchestrator import EnrollmentOrchestrator


class _StubOrchestrator(EnrollmentOrchestrator):
    """Bypass heavy model loading; exercise activation logic in isolation."""

    def __init__(self, stages: dict) -> None:  # noqa: D107 - test double
        self.stage_activation = stages
        self._config = {
            "models": {"detector": "d.onnx", "recognizer": "r.onnx"},
            "pipeline": {"identity_check_threshold": 0.48, "min_valid_variants": 10},
            "embedding": {"backend": "mobilefacenet"},
        }
        self._seed = 42
        self.stats = {"low_variant_count": 0, "low_variant_students": []}
        # build_provenance() reads this to stamp a partial bundle undeployable;
        # a stub without it raises AttributeError instead of exercising the flag.
        self._partial_bundle = False


def _stage(requested: bool, active: bool) -> dict:
    return {"requested": requested, "active": active}


class TestDegradedStages:
    def test_all_active_reports_none_degraded(self) -> None:
        orch = _StubOrchestrator(
            {"tier1_classical": _stage(True, True), "tier2_pose": _stage(True, True)}
        )
        assert orch.degraded_stages() == []

    def test_requested_but_inactive_is_degraded(self) -> None:
        orch = _StubOrchestrator(
            {"tier2_pose": _stage(True, False), "tier1_classical": _stage(True, True)}
        )
        assert orch.degraded_stages() == ["tier2_pose"]

    def test_not_requested_and_inactive_is_not_degraded(self) -> None:
        """A stage switched off in config is a choice, not a failure."""
        orch = _StubOrchestrator({"tier2_3ddfa": _stage(False, False)})
        assert orch.degraded_stages() == []

    def test_multiple_degraded_are_sorted(self) -> None:
        orch = _StubOrchestrator(
            {
                "tier2_pose": _stage(True, False),
                "background_compositor": _stage(True, False),
                "tier1_classical": _stage(True, True),
            }
        )
        assert orch.degraded_stages() == ["background_compositor", "tier2_pose"]


class TestValidateStageActivation:
    def test_passes_when_nothing_degraded(self) -> None:
        orch = _StubOrchestrator({"tier1_classical": _stage(True, True)})
        orch.validate_stage_activation()  # must not raise

    def test_raises_when_stage_degraded(self) -> None:
        orch = _StubOrchestrator({"tier2_pose": _stage(True, False)})
        with pytest.raises(RuntimeError, match="tier2_pose"):
            orch.validate_stage_activation()

    def test_error_message_is_actionable(self) -> None:
        orch = _StubOrchestrator({"background_compositor": _stage(True, False)})
        with pytest.raises(RuntimeError) as exc:
            orch.validate_stage_activation()
        msg = str(exc.value)
        assert "--allow-degraded" in msg
        assert "reduced augmentation set" in msg

    def test_allow_degraded_permits_run(self) -> None:
        orch = _StubOrchestrator({"tier2_pose": _stage(True, False)})
        orch.validate_stage_activation(allow_degraded=True)  # must not raise


class TestProvenance:
    def test_provenance_records_degraded_stages(self) -> None:
        orch = _StubOrchestrator(
            {"tier2_pose": _stage(True, False), "tier1_classical": _stage(True, True)}
        )
        prov = orch.build_provenance()["pipeline_provenance"]
        assert prov["degraded_stages"] == ["tier2_pose"]
        assert prov["fully_activated"] is False

    def test_provenance_marks_clean_build(self) -> None:
        orch = _StubOrchestrator({"tier1_classical": _stage(True, True)})
        prov = orch.build_provenance()["pipeline_provenance"]
        assert prov["fully_activated"] is True
        assert prov["degraded_stages"] == []

    def test_provenance_surfaces_thin_enrollments(self) -> None:
        """min_valid_variants is alert-only, so thin enrolments must be visible."""
        orch = _StubOrchestrator({"tier1_classical": _stage(True, True)})
        orch.stats = {
            "low_variant_count": 2,
            "low_variant_students": [
                {"student_id": "S1", "accepted": 3, "required": 10},
                {"student_id": "S2", "accepted": 1, "required": 10},
            ],
        }
        prov = orch.build_provenance()["pipeline_provenance"]
        assert prov["low_variant_count"] == 2
        assert [s["student_id"] for s in prov["low_variant_enrollments"]] == ["S1", "S2"]

    def test_provenance_clean_when_no_thin_enrollments(self) -> None:
        orch = _StubOrchestrator({"tier1_classical": _stage(True, True)})
        prov = orch.build_provenance()["pipeline_provenance"]
        assert prov["low_variant_count"] == 0
        assert prov["low_variant_enrollments"] == []

    def test_provenance_captures_models_and_thresholds(self) -> None:
        orch = _StubOrchestrator({"tier1_classical": _stage(True, True)})
        prov = orch.build_provenance()["pipeline_provenance"]
        assert prov["models"]["recognizer"] == "r.onnx"
        assert prov["models"]["embedding_backend"] == "mobilefacenet"
        assert prov["thresholds"]["identity_check_threshold"] == 0.48
        assert prov["random_seed"] == 42
