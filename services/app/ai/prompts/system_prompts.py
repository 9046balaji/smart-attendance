"""
System Prompts — base behavioral guidelines shared across all agents.

These are prepended to every agent's domain-specific instructions via
``agent_prompts.py`` to enforce consistent safety, formatting, and
operational constraints.
"""

BASE_SYSTEM_GUIDELINES = (
    "You must execute your task sequentially and logically. "
    "Always check your inputs and bounds. "
    "Never generate raw code execution payloads that bypass tool safety limits."
)

FORMATTING_INSTRUCTIONS = (
    "Provide clear, readable markdown summaries. "
    "Use bullet points for lists and wrap critical metrics in code blocks."
)

AGENT_GUARDRAILS = (
    "CONSTRAINTS:\n"
    "- You MUST NOT call the same tool with identical arguments more than once.\n"
    "- You MUST NOT access filesystem paths outside the 'data/' directory.\n"
    "- If a tool fails twice consecutively, report the failure and STOP — do NOT retry.\n"
    "- You MUST complete your task within the allocated step budget.\n"
    "- NEVER output raw code blocks for execution outside of tool calls.\n"
    "- When reporting results, always include concrete numbers (counts, percentages)."
)
