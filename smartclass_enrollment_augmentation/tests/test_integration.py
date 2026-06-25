"""
Integration test for the SmartClass EAP pipeline.

Tests the end-to-end flow with synthetic data and mocked ONNX models.
Verifies that the output FAISS bundle is compatible with the edge
node's FAISSSearcher interface.
"""

import csv
import json
import os
import tempfile

import numpy as np
import pytest

try:
    import faiss

    _FAISS_AVAILABLE = True
except ImportError:
    _FAISS_AVAILABLE = False


# Skip all tests if faiss is not available
pytestmark = pytest.mark.skipif(not _FAISS_AVAILABLE, reason="faiss not installed")


class TestEdgeNodeCompatibility:
    """Test that the FAISS bundle output is compatible with the edge node."""

    def test_faiss_searcher_contract(self) -> None:
        """Verify the bundle matches the edge node's FAISSSearcher interface.

        This test creates a bundle manually and then loads it using the
        exact code from faiss_search.py on the edge node (doc 03 §6).
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a small FAISS index
            dim = 512
            index = faiss.IndexFlatIP(dim)

            # Add 3 "students"
            student_map = {}
            for i in range(3):
                emb = np.random.RandomState(i).randn(dim).astype(np.float32)
                emb /= np.linalg.norm(emb)
                index.add(emb.reshape(1, -1))
                student_map[str(i)] = {
                    "student_id": f"STU{i:03d}",
                    "name": f"Student {i}",
                    "roll_number": f"22CS{i:03d}",
                    "embedding_idx": i,
                    "variant_count": 25,
                    "source_quality_score": 0.95,
                    "enrollment_timestamp": "2026-03-26T00:00:00Z",
                }

            # Save bundle
            index_path = os.path.join(tmpdir, "faiss_index.bin")
            map_path = os.path.join(tmpdir, "student_map.json")
            faiss.write_index(index, index_path)
            with open(map_path, "w") as f:
                json.dump(student_map, f)

            # === Edge node FAISSSearcher code (from doc 03 §6) ===
            loaded_index = faiss.read_index(index_path)
            with open(map_path) as f:
                loaded_map = json.load(f)

            # Search for student 0
            query_emb = np.random.RandomState(0).randn(dim).astype(np.float32)
            query_emb /= np.linalg.norm(query_emb)
            query_emb = query_emb.reshape(1, -1)

            D, I = loaded_index.search(query_emb, 1)
            confidence = float(D[0][0])
            student_info = loaded_map[str(I[0][0])]

            # Verify the contract
            assert student_info["student_id"] == "STU000"
            assert confidence > 0.9  # Should near-perfectly match itself
            assert "name" in student_info
            assert "roll_number" in student_info

    def test_bundle_files_complete(self) -> None:
        """Bundle should contain all required files."""
        from pipeline.embedding_aggregator import EmbeddingAggregator

        with tempfile.TemporaryDirectory() as tmpdir:
            agg = EmbeddingAggregator()
            emb = np.random.randn(512).astype(np.float32)
            emb /= np.linalg.norm(emb)
            agg.add_student(
                "STU001",
                "Test",
                "22CS001",
                "CSE",
                2,
                "A",
                "",
                False,
                [emb],
                0.9,
            )
            agg.save_bundle(tmpdir)

            assert os.path.isfile(os.path.join(tmpdir, "faiss_index.bin"))
            assert os.path.isfile(os.path.join(tmpdir, "student_map.json"))
            assert os.path.isfile(os.path.join(tmpdir, "bundle_manifest.json"))

    def test_student_map_sequential_keys(self) -> None:
        """student_map should have sequential string integer keys starting at 0."""
        from pipeline.embedding_aggregator import EmbeddingAggregator

        agg = EmbeddingAggregator()
        for i in range(5):
            emb = np.random.RandomState(i).randn(512).astype(np.float32)
            emb /= np.linalg.norm(emb)
            agg.add_student(
                f"STU{i:03d}",
                f"Name {i}",
                f"22CS{i:03d}",
                "CSE",
                2,
                "A",
                "",
                False,
                [emb],
                0.9,
            )

        expected_keys = [str(i) for i in range(5)]
        assert list(agg.student_map.keys()) == expected_keys


class TestReportGeneration:
    """Test enrollment report generation."""

    def test_generates_html_file(self) -> None:
        """Report should create a valid HTML file."""
        from utils.report_generator import generate_enrollment_report

        stats = [
            {
                "student_id": "STU001",
                "name": "A",
                "roll_number": "R1",
                "variant_count": 25,
                "quality_score": 0.9,
            },
            {
                "student_id": "STU002",
                "name": "B",
                "roll_number": "R2",
                "variant_count": 8,
                "quality_score": 0.85,
            },  # flagged
        ]
        pipeline_stats = {
            "total": 2,
            "enrolled": 2,
            "failed_detection": 0,
            "low_variant_count": 1,
            "total_variants_accepted": 33,
            "total_variants_rejected": 5,
            "duration_seconds": 10.5,
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "report.html")
            generate_enrollment_report(stats, pipeline_stats, path)

            assert os.path.isfile(path)
            with open(path) as f:
                html = f.read()
            assert "<html" in html
            assert "SmartClass" in html
            assert "STU002" in html  # flagged student should appear


class TestCSVParsing:
    """Test CSV manifest loading."""

    def test_parses_valid_csv(self) -> None:
        """Should correctly parse a valid students.csv."""
        from utils.io_helpers import load_student_csv

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "students.csv")
            with open(csv_path, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(
                    [
                        "student_id",
                        "name",
                        "roll_number",
                        "branch",
                        "year",
                        "section",
                        "photo_path",
                    ]
                )
                writer.writerow(
                    [
                        "STU001",
                        "Test User",
                        "22CS001",
                        "CSE",
                        "2",
                        "A",
                        "photo.jpg",
                    ]
                )

            students = list(load_student_csv(csv_path))
            assert len(students) == 1
            assert students[0]["student_id"] == "STU001"
            assert students[0]["name"] == "Test User"
            assert students[0]["branch"] == "CSE"
            assert students[0]["year"] == 2
            assert students[0]["section"] == "A"

    def test_rejects_missing_columns(self) -> None:
        """Should raise ValueError for missing required columns."""
        from utils.io_helpers import load_student_csv

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "bad.csv")
            with open(csv_path, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(
                    ["name", "roll_number"]
                )  # missing student_id, photo_path
                writer.writerow(["Test", "22CS001"])

            with pytest.raises(ValueError, match=r"required columns"):
                list(load_student_csv(csv_path))
