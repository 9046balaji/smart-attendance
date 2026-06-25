"""
Tests for edge compiler schema compatibility.

Covers:
    - student_map.json schema backward compatibility
    - get_reverse_map handles schema v1 and v2
    - StudentEntry fields remain unchanged
    - Edge bundle consumer compatibility
"""

import json

from edge.edge_compiler import get_reverse_map


class TestReverseMapSchemaCompat:
    """Test reverse map handles both schema v1 and v2."""

    def test_schema_v1_single_idx(self):
        """Schema v1: single embedding_idx should work."""
        student_map = {
            "schema_version": 1,
            "students": [
                {
                    "id": "S001",
                    "name": "Test",
                    "roll_number": "R001",
                    "embedding_idx": 0,
                },
                {
                    "id": "S002",
                    "name": "Test2",
                    "roll_number": "R002",
                    "embedding_idx": 1,
                },
            ],
        }
        rmap = get_reverse_map(student_map)
        assert 0 in rmap
        assert 1 in rmap
        assert rmap[0]["id"] == "S001"
        assert rmap[1]["id"] == "S002"

    def test_schema_v2_indices_list(self):
        """Schema v2: embedding_indices list should work."""
        student_map = {
            "schema_version": 2,
            "students": [
                {
                    "id": "S001",
                    "name": "Test",
                    "embedding_idx": 0,
                    "embedding_indices": [0, 1],
                    "sessions": [
                        {"version": 1, "faiss_index": 0},
                        {"version": 2, "faiss_index": 1},
                    ],
                },
            ],
        }
        rmap = get_reverse_map(student_map)
        assert 0 in rmap
        assert 1 in rmap
        assert rmap[0]["id"] == "S001"
        assert rmap[1]["id"] == "S001"

    def test_empty_students(self):
        """Empty students list should return empty reverse map."""
        student_map = {"schema_version": 2, "students": []}
        rmap = get_reverse_map(student_map)
        assert len(rmap) == 0

    def test_missing_students_key(self):
        """Missing students key should return empty reverse map."""
        student_map = {"schema_version": 2}
        rmap = get_reverse_map(student_map)
        assert len(rmap) == 0


class TestStudentEntrySchema:
    """Test that StudentEntry schema remains backward-compatible."""

    def test_required_fields_present(self):
        """StudentEntry should have all required fields."""
        from dataclasses import fields as dc_fields

        from pipeline.embedding_aggregator import StudentEntry

        field_names = {f.name for f in dc_fields(StudentEntry)}
        required = {
            "id",
            "name",
            "roll_number",
            "branch",
            "year",
            "section",
            "dob",
            "augmentation_used",
            "embedding_idx",
            "variant_count",
            "source_quality_score",
            "enrollment_timestamp",
        }
        assert required.issubset(
            field_names
        ), f"Missing required fields: {required - field_names}"

    def test_field_types(self):
        """StudentEntry fields should have correct types."""
        from dataclasses import fields as dc_fields

        from pipeline.embedding_aggregator import StudentEntry

        type_map = {f.name: f.type for f in dc_fields(StudentEntry)}
        assert type_map["id"] is str
        assert type_map["name"] is str
        assert type_map["year"] is int
        assert type_map["augmentation_used"] is bool
        assert type_map["embedding_idx"] is int
        assert type_map["variant_count"] is int
        assert type_map["source_quality_score"] is float


class TestStudentMapPayload:
    """Test student_map.json envelope structure."""

    def test_v1_schema_parseable(self):
        """Schema v1 payload should be valid JSON and parseable."""
        payload = {
            "schema_version": 1,
            "model": "w600k_mbf.onnx",
            "embedding_dim": 512,
            "students": [
                {
                    "id": "S001",
                    "name": "Test Student",
                    "roll_number": "R001",
                    "branch": "CSE",
                    "year": 2026,
                    "section": "A",
                    "dob": "2000-01-01",
                    "augmentation_used": True,
                    "embedding_idx": 0,
                    "variant_count": 15,
                    "source_quality_score": 0.95,
                    "enrollment_timestamp": "2026-01-01T00:00:00+00:00",
                },
            ],
        }
        # Verify roundtrip
        serialized = json.dumps(payload)
        parsed = json.loads(serialized)
        assert parsed["schema_version"] == 1
        assert len(parsed["students"]) == 1
        assert parsed["students"][0]["embedding_idx"] == 0

    def test_v2_backward_compat(self):
        """Schema v2 should include v1-compatible embedding_idx."""
        payload = {
            "schema_version": 2,
            "embedding_dim": 512,
            "students": [
                {
                    "id": "S001",
                    "name": "Test",
                    "embedding_idx": 0,
                    "embedding_indices": [0, 1],
                },
            ],
        }
        # v1 consumers read embedding_idx; v2 reads embedding_indices
        student = payload["students"][0]
        assert "embedding_idx" in student  # v1 compat
        assert "embedding_indices" in student  # v2 feature
        assert student["embedding_idx"] == student["embedding_indices"][0]


class TestEdgeCompilerImports:
    """Test that edge compiler module imports correctly."""

    def test_compile_edge_bundle_importable(self):
        from edge.edge_compiler import compile_edge_bundle

        assert callable(compile_edge_bundle)

    def test_get_reverse_map_importable(self):
        from edge.edge_compiler import get_reverse_map

        assert callable(get_reverse_map)

    def test_compile_edge_bundles_importable(self):
        from edge.edge_compiler import compile_edge_bundles

        assert callable(compile_edge_bundles)
