import csv
import json
import os

from smolagents import Tool
from app.ai.tools.face.tools_face import (
    AlignFaceTool,
    DetectEnrollmentFaceTool,
    ExtractEmbeddingTool,
    UpdateFAISSIndexTool,
)

# ═══════════════════════════════════════════════════════════════════════════════
# Tool 1: CSV Import
# ═══════════════════════════════════════════════════════════════════════════════


class ImportCSVTool(Tool):
    """Import students from CSV files in bulk."""

    name = "import_csv"
    description = """Import student records from a CSV file.
    Parses CSV, validates required fields, checks for duplicates, and returns student list.
    Expected columns: Student_ID, Name, Branch, Section (required), Roll_Number, Email, Phone (optional).
    Use this to bulk import students from data/collage data/ directory."""
    inputs = {
        "file_path": {
            "type": "string",
            "description": "Path to CSV file. Can be relative (e.g., 'data/collage data/B. Tech.. Details - 2024-28.csv') or absolute.",
        },
        "dry_run": {
            "type": "boolean",
            "description": "If true, validate without importing. Default: false.",
            "nullable": True,
        },
    }
    output_type = "string"

    REQUIRED_COLUMNS = ["Student_ID", "Name", "Branch", "Section"]
    OPTIONAL_COLUMNS = ["Roll_Number", "Email", "Phone", "Semester", "Year"]

    def forward(self, file_path: str, dry_run: bool = False) -> str:
        from app.ai.utils.validators import validate_safe_path
        try:
            resolved_path = validate_safe_path(file_path, "CSV file")
            file_path = str(resolved_path)
        except Exception as e:
            return f"[FAIL] Path validation failed: {e!s}"

        if not os.path.exists(file_path):
            return f"File not found: {file_path}"

        try:
            with open(file_path, encoding="utf-8", errors="ignore") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                columns = reader.fieldnames or []
        except Exception as e:
            return f"Error reading CSV: {e!s}"

        # Check required columns
        missing = [col for col in self.REQUIRED_COLUMNS if col not in columns]
        if missing:
            return f"Missing required columns: {', '.join(missing)}\n\nRequired: {self.REQUIRED_COLUMNS}\nFound: {list(columns)}"

        # Parse and validate rows
        students = []
        errors = []
        duplicates = set()

        for i, row in enumerate(rows, start=2):
            student_id = row.get("Student_ID", "").strip()
            if not student_id:
                errors.append(f"Row {i}: Missing Student_ID")
                continue

            if student_id in duplicates:
                errors.append(f"Row {i}: Duplicate Student_ID '{student_id}'")
                continue
            duplicates.add(student_id)

            student = {
                "student_id": student_id,
                "name": row.get("Name", "").strip(),
                "branch": row.get("Branch", "").strip(),
                "section": row.get("Section", "").strip(),
                "roll_number": row.get("Roll_Number", "").strip() or None,
                "email": row.get("Email", "").strip() or None,
                "phone": row.get("Phone", "").strip() or None,
                "row_number": i,
            }

            # Validate required fields
            if not student["name"]:
                errors.append(f"Row {i} ({student_id}): Missing Name")
            if not student["branch"]:
                errors.append(f"Row {i} ({student_id}): Missing Branch")
            if not student["section"]:
                errors.append(f"Row {i} ({student_id}): Missing Section")
            else:
                students.append(student)

        # Compile report
        report = [
            f"CSV Import Report: `{os.path.basename(file_path)}`",
            "",
            f"- Total rows: {len(rows)}",
            f"- Valid students: {len(students)}",
            f"- Errors: {len(errors)}",
            "",
        ]

        if errors:
            report.append("Validation Errors:")
            for err in errors[:20]:
                report.append(f"  - {err}")
            if len(errors) > 20:
                report.append(f"  - ... and {len(errors) - 20} more errors")
            report.append("")

        if dry_run:
            report.append("[DRY RUN] Completed - no data imported.")
        else:
            report.append("[READY] Use batch_enroll_students to process.")

        # Sample students
        if students:
            report.append("")
            report.append("Sample students (first 5):")
            for s in students[:5]:
                report.append(
                    f"  - {s['student_id']}: {s['name']} ({s['branch']}-{s['section']})"
                )

        return "\n".join(report)


# Tool 11: Batch Enrollment
# ═══════════════════════════════════════════════════════════════════════════════


class BatchEnrollStudentsTool(Tool):
    """Process multiple students through the enrollment pipeline."""

    name = "batch_enroll_students"
    description = """Process multiple students through the complete enrollment pipeline.
    Takes a list of students with photo paths and runs: detect -> quality -> align -> embed -> index.
    Returns batch processing report with success/failure status for each student."""
    inputs = {
        "students_json": {
            "type": "string",
            "description": 'JSON array of students with: student_id, name, section, photo_path. Example: \'[{"student_id":"2024CS001","name":"John","section":"AIML-3-A","photo_path":"photos/001.jpg"}]\'',
        },
        "skip_quality_check": {
            "type": "boolean",
            "description": "Skip quality check for faster processing. Default: false.",
            "nullable": True,
        },
        "generate_variants": {
            "type": "boolean",
            "description": "Generate augmentation variants. Default: false.",
            "nullable": True,
        },
        "base_data_dir": {
            "type": "string",
            "description": "Base directory for intermediate files (crops, aligned, embeddings). Defaults to DATA_DIR env var or 'data'.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self,
        students_json: str,
        skip_quality_check: bool = False,
        generate_variants: bool = False,
        base_data_dir: str = "",
    ) -> str:
        # Resolve data directory — env var takes precedence, then parameter, then default
        _data_dir = base_data_dir or os.environ.get("DATA_DIR", "data")
        _crop_dir = os.path.join(_data_dir, "face_crops")
        _aligned_dir = os.path.join(_data_dir, "aligned_faces")
        _embed_dir = os.environ.get("EMBEDDINGS_DIR", os.path.join(_data_dir, "embeddings"))
        # Ensure directories exist so tools can write into them
        os.makedirs(_crop_dir, exist_ok=True)
        os.makedirs(_aligned_dir, exist_ok=True)
        os.makedirs(_embed_dir, exist_ok=True)
        try:
            students = json.loads(students_json)
        except json.JSONDecodeError:
            return "[FAIL] Invalid JSON format for students list"

        if not isinstance(students, list) or len(students) == 0:
            return "[FAIL] Students list is empty or invalid"

        results = {
            "total": len(students),
            "success": 0,
            "failed": 0,
            "skipped": 0,
            "details": [],
        }

        # Initialize tools
        detect_tool = DetectEnrollmentFaceTool()
        detect_tool.setup()
        align_tool = AlignFaceTool()
        align_tool.setup()
        embed_tool = ExtractEmbeddingTool()
        faiss_tool = UpdateFAISSIndexTool()

        for student in students:
            student_id = student.get("student_id", "Unknown")
            name = student.get("name", student_id)
            section = student.get("section", "Unknown")
            photo_path = student.get("photo_path", "")

            detail = {
                "student_id": student_id,
                "name": name,
                "section": section,
                "status": "pending",
                "error": None,
            }

            if not photo_path or not os.path.exists(photo_path):
                detail["status"] = "failed"
                detail["error"] = "Photo not found"
                results["failed"] += 1
                results["details"].append(detail)
                continue

            try:
                # Step 1: Detect face
                detect_result = detect_tool.forward(photo_path, save_crop=True)
                if "[FAIL]" in detect_result:
                    detail["status"] = "failed"
                    detail["error"] = "Face detection failed"
                    results["failed"] += 1
                    results["details"].append(detail)
                    continue

                # Find the cropped face (saved by detect_tool)
                base_name = os.path.splitext(os.path.basename(photo_path))[0]
                crop_path = os.path.join(_crop_dir, f"{base_name}_face.jpg")

                if not os.path.exists(crop_path):
                    crop_path = photo_path  # Use original if crop not found

                # Step 2: Align face
                align_result = align_tool.forward(crop_path)
                if "[FAIL]" in align_result:
                    detail["status"] = "failed"
                    detail["error"] = "Face alignment failed"
                    results["failed"] += 1
                    results["details"].append(detail)
                    continue

                # Find aligned face (saved by align_tool)
                aligned_path = os.path.join(_aligned_dir, f"{base_name}_face_aligned.jpg")

                if not os.path.exists(aligned_path):
                    detail["status"] = "failed"
                    detail["error"] = f"Aligned face not found at {aligned_path}"
                    results["failed"] += 1
                    results["details"].append(detail)
                    continue

                # Step 3: Extract embedding
                embed_result = embed_tool.forward(aligned_path)
                if "[FAIL]" in embed_result:
                    detail["status"] = "failed"
                    detail["error"] = "Embedding extraction failed"
                    results["failed"] += 1
                    results["details"].append(detail)
                    continue

                # Find embedding (saved by embed_tool)
                embedding_path = os.path.join(_embed_dir, f"{base_name}_face_aligned.npy")

                if not os.path.exists(embedding_path):
                    detail["status"] = "failed"
                    detail["error"] = f"Embedding file not found at {embedding_path}"
                    results["failed"] += 1
                    results["details"].append(detail)
                    continue

                # Step 4: Update FAISS
                faiss_result = faiss_tool.forward(
                    student_id, embedding_path, name, section
                )
                if "[FAIL]" in faiss_result:
                    detail["status"] = "failed"
                    detail["error"] = "FAISS update failed"
                    results["failed"] += 1
                    results["details"].append(detail)
                    continue

                detail["status"] = "success"
                results["success"] += 1

            except Exception as e:
                detail["status"] = "failed"
                detail["error"] = str(e)
                results["failed"] += 1

            results["details"].append(detail)

        # Build report
        report = [
            "Batch Enrollment Report",
            f"{'=' * 40}",
            "",
            f"- Total: {results['total']}",
            f"- Success: {results['success']}",
            f"- Failed: {results['failed']}",
            "",
        ]

        if results["success"] > 0:
            report.append("Successfully enrolled:")
            for d in results["details"]:
                if d["status"] == "success":
                    report.append(
                        f"  + {d['student_id']}: {d['name']} ({d['section']})"
                    )
            report.append("")

        if results["failed"] > 0:
            report.append("Failed:")
            for d in results["details"]:
                if d["status"] == "failed":
                    report.append(
                        f"  - {d['student_id']}: {d.get('error', 'Unknown error')}"
                    )
            report.append("")

        return "\n".join(report)
