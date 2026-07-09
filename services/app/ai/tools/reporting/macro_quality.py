"""
Macro Quality Tool — Runs all quality checks in a single deterministic call.
Collapses 6 agent steps into a single tool invocation.
"""

import os

from app.ai.tools.reporting.quality_tools import (
    BlurDetectionTool,
    BrightnessCheckTool,
    FaceDetectionTool,
    ImageResolutionTool,
    OcclusionCheckTool,
    PoseEstimationTool,
)
from app.ai.utils.validators import validate_safe_path
from PIL import Image
from smolagents import Tool


class RunAllQualityChecksTool(Tool):
    name = "run_all_quality_checks"
    description = (
        "Run ALL quality checks (resolution, face detection, blur, lighting, "
        "pose, occlusion) on a student photo file in one call. Returns "
        "a consolidated verdict and detailed parameters."
    )
    inputs = {
        "photo_path": {
            "type": "string",
            "description": "Path to the photo file to check.",
        }
    }
    output_type = "string"

    def forward(self, photo_path: str) -> str:
        try:
            resolved_path = validate_safe_path(photo_path, "photo")
            photo_path = str(resolved_path)
        except Exception as e:
            return f"[FAIL] Path validation failed: {e!s}"

        if not os.path.exists(photo_path):
            return f"[FAIL] File not found: {photo_path}"

        try:
            img = Image.open(photo_path).convert("RGB")
        except Exception as e:
            return f"[FAIL] Failed to load image: {e!s}"

        # Initialize and setup check tools
        res_tool = ImageResolutionTool()
        face_tool = FaceDetectionTool()
        face_tool.setup()
        blur_tool = BlurDetectionTool()
        bright_tool = BrightnessCheckTool()
        pose_tool = PoseEstimationTool()
        pose_tool.setup()
        occl_tool = OcclusionCheckTool()
        occl_tool.setup()

        # Run checks
        try:
            res_res = res_tool.forward(img)
            face_res = face_tool.forward(img)
            blur_res = blur_tool.forward(img)
            bright_res = bright_tool.forward(img)
            pose_res = pose_tool.forward(img)
            occl_res = occl_tool.forward(img)
        except Exception as e:
            return f"[FAIL] Quality check pipeline error: {e!s}"

        # Consolidate results
        checks = {
            "resolution": res_res,
            "face_detection": face_res,
            "blur": blur_res,
            "brightness": bright_res,
            "pose": pose_res,
            "occlusion": occl_res,
        }

        # Check for failures. In quality_tools:
        # - Failures contain "FAIL" or "REJECT" or indicate issues.
        # Let's inspect checks output format to see what indicates a pass/fail.
        # From quality_tools.py, resolution, blur, brightness, pose, occlusion
        # return strings starting with "[PASS]" or "[FAIL]".
        failed_checks = [k for k, v in checks.items() if "[FAIL]" in v or "FAIL" in v.upper()]
        
        # Let's determine overall verdict
        if failed_checks:
            verdict = "REJECTED"
            summary = f"Photo REJECTED due to failed checks: {', '.join(failed_checks)}."
        else:
            verdict = "ACCEPTED"
            summary = "Photo ACCEPTED. All quality checks passed."

        report = [
            f"VERDICT: {verdict}",
            summary,
            "",
            "DETAILED QUALITY METRICS:",
        ]
        for k, v in checks.items():
            report.append(f"### {k.capitalize()}:")
            report.append(v)
            report.append("")

        return "\n".join(report)
