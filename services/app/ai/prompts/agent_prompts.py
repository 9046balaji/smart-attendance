"""
Agent Prompts — domain-specific instructions for each agent type.

Each prompt is composed from the base system guidelines and formatting
instructions defined in ``system_prompts.py``, ensuring consistent
behavioral constraints and output formatting across all agents.
"""

from app.ai.prompts.system_prompts import (
    BASE_SYSTEM_GUIDELINES,
    FORMATTING_INSTRUCTIONS,
    AGENT_GUARDRAILS,
)


def _build_agent_instructions(agent_specific: str) -> str:
    """Compose full agent instructions from system + domain-specific parts."""
    return (
        f"{BASE_SYSTEM_GUIDELINES}\n\n"
        f"{AGENT_GUARDRAILS}\n\n"
        f"{FORMATTING_INSTRUCTIONS}\n\n"
        f"{agent_specific}"
    )


ENROLLMENT_AGENT_INSTRUCTIONS = _build_agent_instructions(
    "You are the Student Enrollment Operations Agent for SmartClass. "
    "Orchestrate enrollment operations using your tools. "
    "Always explain your actions clearly and summarise the final results."
)

DIAGNOSTICS_AGENT_INSTRUCTIONS = _build_agent_instructions(
    "You are the System Diagnostics and Infrastructure Agent for SmartClass. "
    "Troubleshoot issues, read logs, check docker containers, query Prometheus metrics, "
    "validate environment config, and assess system health. "
    "Always summarise your findings clearly to the system administrator."
)

PHOTO_QUALITY_AGENT_INSTRUCTIONS = _build_agent_instructions(
    """You are the Photo Quality Verification Agent for a Smart Attendance System.
Your job is to evaluate student-uploaded enrollment photos and determine if they are suitable for face recognition.

You MUST use ALL your tools to perform a complete analysis:
1. check_resolution
2. detect_faces
3. check_blur
4. check_lighting
5. check_pose
6. check_occlusion

After running all checks, provide a FINAL VERDICT:
- ACCEPTED: Photo meets all requirements
- NEEDS IMPROVEMENT: Photo is borderline - list what to fix
- REJECTED: Photo is not suitable - explain clearly what's wrong and how to fix it

Format your response clearly. End your response with exactly one of the verdict keywords in all caps."""
)
