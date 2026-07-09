"""
Backend Integration Tools for FAISS Agent
==========================================
Tools for syncing FAISS indices with the main backend API.
"""

import json
import os

from smolagents import Tool

from smartclass_common.api_client import get_api_client


class SyncFromBackendTool(Tool):
    name = "sync_from_backend"
    description = (
        "Download FAISS bundle from the main backend API for a specific section."
    )
    inputs = {
        "section_id": {
            "type": "string",
            "description": "Section ID (e.g., 'AIML-3-A')",
        },
        "save_path": {
            "type": "string",
            "description": "Local path to save the bundle",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(self, section_id: str, save_path: str | None = None) -> str:
        if save_path is None:
            save_path = f"data/bundles/{section_id}_bundle.zip"

        try:
            client = get_api_client()

            # Check backend health first
            health = client.health_check()
            if health["status"] != "healthy":
                return f"❌ Backend unhealthy: {health.get('error', 'Unknown error')}"

            # Download bundle
            result = client.get_faiss_bundle(section_id)
            if not result["success"]:
                return f"❌ Failed to download bundle: {result['error']}"

            # Save to file
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            with open(save_path, "wb") as f:
                f.write(result["data"])

            return f"✅ Downloaded FAISS bundle for {section_id}\nSaved to: {save_path}\nSize: {len(result['data'])} bytes"

        except Exception as e:
            return f"❌ Sync failed: {e!s}"


class SyncToBackendTool(Tool):
    name = "sync_to_backend"
    description = "Upload FAISS bundle to the main backend API for a specific section."
    inputs = {
        "section_id": {
            "type": "string",
            "description": "Section ID (e.g., 'AIML-3-A')",
        },
        "bundle_path": {
            "type": "string",
            "description": "Path to the bundle file to upload",
        },
    }
    output_type = "string"

    def forward(self, section_id: str, bundle_path: str) -> str:
        try:
            if not os.path.exists(bundle_path):
                return f"❌ Bundle file not found: {bundle_path}"

            client = get_api_client()

            # Check backend health first
            health = client.health_check()
            if health["status"] != "healthy":
                return f"❌ Backend unhealthy: {health.get('error', 'Unknown error')}"

            # Read bundle file
            with open(bundle_path, "rb") as f:
                bundle_data = f.read()

            # Upload bundle
            result = client.upload_faiss_bundle(section_id, bundle_data)
            if not result["success"]:
                return f"❌ Failed to upload bundle: {result['error']}"

            return f"✅ Uploaded FAISS bundle for {section_id}\nFile: {bundle_path}\nSize: {len(bundle_data)} bytes\nResponse: {result['data']}"

        except Exception as e:
            return f"❌ Upload failed: {e!s}"


class BackendStatusTool(Tool):
    name = "backend_status"
    description = "Check the status of the main backend API and system health."
    inputs = {}
    output_type = "string"

    def forward(self) -> str:
        try:
            client = get_api_client()

            # Check API health
            health = client.health_check()
            status_lines = [f"🏥 **Backend Health**: {health['status']}"]

            if health["status"] == "healthy":
                status_lines.append("✅ API responding normally")
                if "data" in health:
                    status_lines.append(
                        f"📊 Health data: {json.dumps(health['data'], indent=2)}"
                    )
            else:
                status_lines.append(f"❌ Error: {health.get('error', 'Unknown')}")
                return "\n".join(status_lines)

            # Get system status
            system_status = client.get_system_status()
            if system_status["success"]:
                status_lines.append("\n🖥️ **System Status**:")
                status_lines.append(
                    f"```json\n{json.dumps(system_status['data'], indent=2)}\n```"
                )
            else:
                status_lines.append(
                    f"\n⚠️ System status unavailable: {system_status['error']}"
                )

            return "\n".join(status_lines)

        except Exception as e:
            return f"❌ Status check failed: {e!s}"


class ListStudentsTool(Tool):
    name = "list_students_backend"
    description = (
        "Get student list from the main backend API for enrollment verification."
    )
    inputs = {
        "section": {
            "type": "string",
            "description": "Filter by section (optional)",
            "nullable": True,
        },
        "limit": {
            "type": "integer",
            "description": "Maximum number of students to return",
            "nullable": True,
        },
    }
    output_type = "string"

    def forward(self, section: str | None = None, limit: int | None = None) -> str:
        if limit is None:
            limit = 50

        try:
            client = get_api_client()

            # Get students
            result = client.get_students(section=section, limit=limit)
            if not result["success"]:
                return f"❌ Failed to get students: {result['error']}"

            students = result["data"]
            if isinstance(students, dict) and "students" in students:
                students = students["students"]

            if not students:
                return "📝 No students found" + (
                    f" in section {section}" if section else ""
                )

            output_lines = [f"👥 **Students** ({len(students)} found)"]
            if section:
                output_lines[0] += f" in section {section}"

            output_lines.append("")
            for student in students[:limit]:
                sid = student.get("id", "N/A")
                name = student.get("name", "N/A")
                sec = student.get("section", "N/A")
                output_lines.append(f"• {sid} - {name} ({sec})")

            if len(students) > limit:
                output_lines.append(f"\n... and {len(students) - limit} more")

            return "\n".join(output_lines)

        except Exception as e:
            return f"❌ Failed to list students: {e!s}"
