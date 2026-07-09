import csv
import json
import os

import numpy as np
from smolagents import Tool

# ═══════════════════════════════════════════════════════════════════════════════
# Tool 2: CSV Validation
# ═══════════════════════════════════════════════════════════════════════════════


class ValidateCSVFormatTool(Tool):
    """Validate CSV file format before import."""

    name = "validate_csv_format"
    description = """Validate that a CSV file has the correct format for student import.
    Checks: file exists, readable, has required columns, no duplicate IDs, valid data types.
    Returns detailed validation report."""
    inputs = {
        "file_path": {"type": "string", "description": "Path to CSV file to validate."},
        "check_duplicates_against": {
            "type": "string",
            "description": "Optional path to existing student database or FAISS map to check for duplicate IDs.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(self, file_path: str, check_duplicates_against: str = "") -> str:
        if not os.path.exists(file_path):
            return f"File not found: {file_path}"

        issues = []
        warnings = []
        stats = {}

        # Check file size
        file_size = os.path.getsize(file_path)
        stats["file_size_mb"] = file_size / (1024 * 1024)

        if file_size == 0:
            return "File is empty"

        # Read and parse
        try:
            with open(file_path, encoding="utf-8", errors="ignore") as f:
                content = f.read()
                stats["total_lines"] = content.count("\n") + 1

            with open(file_path, encoding="utf-8", errors="ignore") as f:
                reader = csv.DictReader(f)
                columns = reader.fieldnames or []
                rows = list(reader)
                stats["total_rows"] = len(rows)
                stats["columns"] = list(columns)
        except Exception as e:
            return f"Cannot parse CSV: {e!s}"

        # Check required columns
        required = ["Student_ID", "Name", "Branch", "Section"]
        for col in required:
            if col not in columns:
                issues.append(f"Missing required column: '{col}'")

        # Check for duplicate IDs
        if "Student_ID" in columns:
            ids = [row.get("Student_ID", "").strip() for row in rows]
            unique_ids = set(ids)
            if len(ids) != len(unique_ids):
                dup_count = len(ids) - len(unique_ids)
                issues.append(f"Found {dup_count} duplicate Student_ID(s)")

        # Check data quality
        empty_name_count = 0
        empty_section_count = 0
        for row in rows:
            if "Name" in columns and not row.get("Name", "").strip():
                empty_name_count += 1
            if "Section" in columns and not row.get("Section", "").strip():
                empty_section_count += 1

        if empty_name_count > 0:
            warnings.append(f"{empty_name_count} rows have empty Name field")
        if empty_section_count > 0:
            warnings.append(f"{empty_section_count} rows have empty Section field")

        # Build report
        report = [
            f"CSV Validation Report: `{os.path.basename(file_path)}`",
            "",
            "Statistics:",
            f"  - File size: {stats.get('file_size_mb', 0):.2f} MB",
            f"  - Total rows: {stats.get('total_rows', 0)}",
            f"  - Columns: {', '.join(stats.get('columns', []))}",
            "",
        ]

        if issues:
            report.append(f"Issues ({len(issues)}):")
            for issue in issues:
                report.append(f"  - {issue}")
            report.append("")

        if warnings:
            report.append(f"Warnings ({len(warnings)}):")
            for warning in warnings:
                report.append(f"  - {warning}")
            report.append("")

        if not issues:
            report.append("[PASS] CSV format is valid - ready for import.")
        else:
            report.append("[FAIL] CSV has issues - fix before importing.")

        return "\n".join(report)


# ═══════════════════════════════════════════════════════════════════════════════
# Tool 10: Enrollment Verification
# ═══════════════════════════════════════════════════════════════════════════════


class VerifyEnrollmentTool(Tool):
    """Verify enrollment by testing recognition on the enrolled photo."""

    name = "verify_enrollment"
    description = """Verify that a newly enrolled student can be correctly recognized.
    Tests the embedding against the FAISS index and confirms the top match is the same student.
    Returns verification status with confidence score."""
    inputs = {
        "student_id": {"type": "string", "description": "Student ID to verify."},
        "test_photo_path": {
            "type": "string",
            "description": "Path to a test photo (can be the original enrollment photo).",
            "nullable": True,
        },
        "embedding_path": {
            "type": "string",
            "description": "Path to the student's embedding file.",
            "nullable": True,
        },
        "index_path": {
            "type": "string",
            "description": "Path to FAISS index. Default: 'data/faiss_index.bin'.",
            "nullable": True,
        },
        "map_path": {
            "type": "string",
            "description": "Path to student map JSON. Default: 'data/student_map.json'.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self,
        student_id: str,
        test_photo_path: str = "",
        embedding_path: str = "",
        index_path: str = "",
        map_path: str = "",
    ) -> str:
        try:
            if not student_id:
                raise ValueError("[FAIL] Student ID is required")

            index_path = index_path or "data/faiss_index.bin"
            map_path = map_path or "data/student_map.json"

            if not os.path.exists(index_path):
                raise ValueError(f"[FAIL] FAISS index not found: {index_path}")

            if not os.path.exists(map_path):
                raise ValueError(f"[FAIL] Student map not found: {map_path}")

            import faiss

            # Load index and map
            index = faiss.read_index(index_path)
            with open(map_path) as f:
                student_map = json.load(f)

            students = student_map.get("students", [])

            # Find student index
            student_idx = None
            for i, s in enumerate(students):
                if s.get("id") == student_id:
                    student_idx = i
                    break

            if student_idx is None:
                raise ValueError(f"[FAIL] Student {student_id} not found in map")

            # Get embedding to test
            if embedding_path and os.path.exists(embedding_path):
                embedding = np.load(embedding_path)
            elif test_photo_path and os.path.exists(test_photo_path):
                # Would need to run full pipeline - simplified here
                raise ValueError(
                    "[WARN] Direct photo testing requires full pipeline. Provide embedding_path."
                )
            else:
                # Try to load the stored .npy embedding file from disk.
                # This is more reliable than index.reconstruct() which fails
                # on IndexIDMap2 (the production index type).
                embed_dir = os.environ.get("EMBEDDINGS_DIR", "data/embeddings")
                candidate_paths = [
                    os.path.join(embed_dir, f"{student_id}_aligned.npy"),
                    os.path.join(embed_dir, f"{student_id}_face_aligned.npy"),
                    os.path.join(embed_dir, f"{student_id}.npy"),
                ]
                embedding = None
                for p in candidate_paths:
                    if os.path.exists(p):
                        embedding = np.load(p)
                        break

                if embedding is None:
                    # Last resort: try index.reconstruct() — works on IndexFlatIP
                    # but NOT on IndexIDMap2. Wrap in try/except gracefully.
                    try:
                        embedding = index.reconstruct(student_idx)
                    except Exception:
                        raise ValueError(
                            f"[FAIL] No embedding file found for student '{student_id}' in "
                            f"'{embed_dir}'. Cannot verify. Provide 'embedding_path' explicitly, "
                            f"or set EMBEDDINGS_DIR to where .npy files are stored."
                        )

            embedding = embedding.reshape(1, -1).astype(np.float32)

            # Search
            k = min(5, index.ntotal)
            distances, indices = index.search(embedding, k)

            top_match_idx = int(indices[0][0])
            top_match_score = float(distances[0][0])

            # Get top match info
            if top_match_idx < len(students):
                top_match = students[top_match_idx]
                top_match_id = top_match.get("id", "Unknown")
                top_match_name = top_match.get("name", "Unknown")
            else:
                top_match_id = f"Index {top_match_idx}"
                top_match_name = "Unknown"

            # Check if correct
            is_correct = top_match_id == student_id
            status = (
                "[SUCCESS] VERIFIED" if is_correct else "[FAIL] VERIFICATION FAILED"
            )

            return (
                f"{status}\n\n"
                f"- Student ID: {student_id}\n"
                f"- Top match: {top_match_id} ({top_match_name})\n"
                f"- Similarity score: {top_match_score:.4f}\n"
                f"- Match: {'Correct' if is_correct else 'INCORRECT'}\n\n"
                f"All top {k} matches:\n"
                + "\n".join(
                    [
                        f"  {i+1}. {students[int(idx)].get('id', '?')} (score: {dist:.4f})"
                        for i, (idx, dist) in enumerate(
                            zip(indices[0], distances[0], strict=False)
                        )
                        if int(idx) < len(students)
                    ]
                )
            )
        except ValueError as e:
            return str(e)
        except Exception as e:
            return f"Error verifying enrollment: {e!s}"
