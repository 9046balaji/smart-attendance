import json
import os

from smolagents import Tool

# Tool 12: Enrollment Status
# ═══════════════════════════════════════════════════════════════════════════════


class GetEnrollmentStatusTool(Tool):
    """Check enrollment status and statistics."""

    name = "get_enrollment_status"
    description = """Get the current enrollment status and statistics.
    Shows total students enrolled, by section, and index health.
    Use to monitor enrollment progress."""
    inputs = {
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
        "section": {
            "type": "string",
            "description": "Filter by section (optional).",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(
        self, index_path: str = "", map_path: str = "", section: str = ""
    ) -> str:
        index_path = index_path or "data/faiss_index.bin"
        map_path = map_path or "data/student_map.json"
        section = section or ""

        stats = {
            "index_exists": os.path.exists(index_path),
            "map_exists": os.path.exists(map_path),
            "total_vectors": 0,
            "total_students": 0,
            "by_section": {},
            "by_branch": {},
            "index_size_mb": 0,
        }

        try:
            import faiss

            if stats["index_exists"]:
                index = faiss.read_index(index_path)
                stats["total_vectors"] = index.ntotal
                stats["index_size_mb"] = os.path.getsize(index_path) / (1024 * 1024)

            if stats["map_exists"]:
                with open(map_path) as f:
                    student_map = json.load(f)

                students = student_map.get("students", [])
                stats["total_students"] = len(students)

                for s in students:
                    sec = s.get("section", "Unknown")
                    branch = s.get(
                        "branch", sec.split("-")[0] if "-" in sec else "Unknown"
                    )

                    stats["by_section"][sec] = stats["by_section"].get(sec, 0) + 1
                    stats["by_branch"][branch] = stats["by_branch"].get(branch, 0) + 1

        except Exception as e:
            return f"[ERROR] Failed to get status: {e!s}"

        # Build report
        report = [
            "Enrollment Status Report",
            f"{'=' * 40}",
            "",
            f"Index: `{index_path}`",
            f"Map: `{map_path}`",
            "",
            "Statistics:",
            f"  - Total vectors: {stats['total_vectors']}",
            f"  - Total students: {stats['total_students']}",
            f"  - Index size: {stats['index_size_mb']:.2f} MB",
            "",
        ]

        if section:
            count = stats["by_section"].get(section, 0)
            report.append(f"Section '{section}': {count} students")
        else:
            if stats["by_section"]:
                report.append("By Section:")
                for sec, count in sorted(stats["by_section"].items())[:20]:
                    report.append(f"  - {sec}: {count}")
                if len(stats["by_section"]) > 20:
                    report.append(
                        f"  - ... and {len(stats['by_section']) - 20} more sections"
                    )

            if stats["by_branch"]:
                report.append("")
                report.append("By Branch:")
                for branch, count in sorted(stats["by_branch"].items()):
                    report.append(f"  - {branch}: {count}")

        # Health check
        report.append("")
        if (
            stats["total_vectors"] == stats["total_students"]
            and stats["total_students"] > 0
        ):
            report.append("[HEALTHY] Index and map are synchronized")
        elif stats["total_vectors"] != stats["total_students"]:
            report.append(
                f"[WARNING] Index/map mismatch: {stats['total_vectors']} vectors vs {stats['total_students']} students"
            )
        else:
            report.append("[EMPTY] No students enrolled yet")

        return "\n".join(report)
