"""
Macro Enrollment Tool — Runs the complete single-student enrollment pipeline.
Collapses face detection, quality check, alignment, embedding, indexing,
and validation into a single tool call.
"""

import os

from app.ai.utils.validators import validate_safe_path
from smolagents import Tool


class ProcessSingleStudentTool(Tool):
    name = "process_single_student"
    description = (
        "Complete single-student enrollment pipeline: validation, quality "
        "checks, alignment, embedding extraction, and FAISS index update. "
        "Returns a detailed enrollment result summary."
    )
    inputs = {
        "photo_path": {
            "type": "string",
            "description": "Path to student photo file.",
        },
        "student_id": {
            "type": "string",
            "description": "Unique identifier for the student.",
        },
        "student_name": {
            "type": "string",
            "description": "Name of the student (optional).",
            "nullable": True,
        },
        "section": {
            "type": "string",
            "description": "Section (e.g. 'AIML-3-A') (optional).",
            "nullable": True,
        },
        "branch": {
            "type": "string",
            "description": "Branch of study (e.g. 'AIML') (optional).",
            "nullable": True,
        },
        "skip_quality_check": {
            "type": "boolean",
            "description": "Whether to skip quality verification check. Default: false.",
            "nullable": True,
        },
        "generate_variants": {
            "type": "boolean",
            "description": "Generate augmented photo variants. Default: false.",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self,
        photo_path: str,
        student_id: str,
        student_name: str | None = None,
        section: str | None = None,
        branch: str | None = None,
        skip_quality_check: bool = False,
        generate_variants: bool = False,
    ) -> str:
        try:
            resolved_photo = validate_safe_path(photo_path, "photo")
            photo_path = str(resolved_photo)
        except Exception as e:
            return f"[FAIL] Path validation failed: {e!s}"

        if not student_id or not student_id.strip():
            return "[FAIL] Student ID is required."

        if not os.path.exists(photo_path):
            return f"[FAIL] Photo not found: {photo_path}"

        from app.ai.tools.enrollment.enrollment_pipeline import EnrollmentPipeline

        try:
            pipeline = EnrollmentPipeline(
                data_dir=os.environ.get("DATA_DIR", "data"),
                use_quality_agent=True,
            )
            result = pipeline.enroll_student(
                student_id=student_id.strip(),
                photo_path=photo_path,
                student_name=student_name,
                section=section,
                branch=branch,
                skip_quality_check=skip_quality_check or False,
                generate_variants=generate_variants or False,
            )

            if result.success:
                return (
                    f"[SUCCESS] Student {student_id} enrolled successfully.\n"
                    f"- Stage reached: {result.stage}\n"
                    f"- Message: {result.message}\n"
                    f"- Aligned face path: {result.aligned_face_path or 'N/A'}\n"
                    f"- Embedding path: {result.embedding_path or 'N/A'}"
                )
            else:
                return (
                    f"[FAIL] Enrollment failed at stage '{result.stage}'.\n"
                    f"- Error: {result.error or 'Unknown error'}\n"
                    f"- Message: {result.message}"
                )
        except Exception as e:
            return f"[FAIL] Pipeline execution failed: {e!s}"
