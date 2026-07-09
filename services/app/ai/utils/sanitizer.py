"""
Agent Output Sanitizer — security filters for LLM-generated text.

Strips potentially dangerous content (HTML tags, script injections)
from raw agent output before it is placed into HTTP responses.
Also provides structured verdict parsing that avoids ambiguous
substring matching.
"""

import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def sanitize_agent_output(text: str, max_length: int = 10000) -> str:
    """
    Strip potentially dangerous content from agent output.

    - Removes HTML tags
    - Removes script-like injection patterns
    - Truncates to ``max_length``

    Parameters
    ----------
    text : str
        Raw output from ``agent.run()``.
    max_length : int
        Maximum character length of the returned string.

    Returns
    -------
    str
        Sanitized output safe for inclusion in HTTP responses.
    """
    if not isinstance(text, str):
        text = str(text)
    # Remove script-like patterns FIRST to block script tags and JS injections
    text = re.sub(r"(?i)(javascript:|on\w+=|<script)", "[BLOCKED]", text)
    # Remove HTML tags
    text = re.sub(r"<[^>]+>", "", text)
    # Remove null bytes
    text = text.replace("\x00", "")
    return text[:max_length]


def parse_verdict(agent_output: str) -> str:
    """
    Extract the final verdict from a quality agent's output using
    strict regex matching.

    Only searches the last 300 characters of the output to avoid
    matching contextual mentions earlier in the text (e.g.
    "This photo was NOT ACCEPTED" should not match as ACCEPTED).

    Parameters
    ----------
    agent_output : str
        The full text output from the quality agent.

    Returns
    -------
    str
        One of ``"ACCEPTED"``, ``"REJECTED"``, ``"NEEDS IMPROVEMENT"``,
        or ``"INCONCLUSIVE"`` if no clear verdict is found.
    """
    if not agent_output:
        return "INCONCLUSIVE"

    # Search only the tail of the output for the final verdict
    tail = agent_output[-300:]

    # Check for direct negation before matching stand-alone accepted keyword
    if re.search(r"\bnot\s+accepted\b", tail, re.IGNORECASE):
        return "REJECTED"

    # Match standalone verdict keywords (word boundaries prevent partial matches)
    match = re.search(
        r"\b(ACCEPTED|REJECTED|NEEDS\s+IMPROVEMENT)\b",
        tail,
        re.IGNORECASE,
    )
    if match:
        verdict = match.group(1).upper()
        if verdict.startswith("NEEDS"):
            return "NEEDS IMPROVEMENT"
        return verdict

    return "INCONCLUSIVE"
