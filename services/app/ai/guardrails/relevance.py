"""
Relevance Classifier & Prompt Injection Guardrail Middleware.

Detects off-topic queries, adversarial prompt injections ("ignore previous instructions",
"override system prompt", "set attendance to 100%"), and jailbreak attempts prior to LLM execution.
"""

import re
import logging
from typing import Dict, Any, Tuple

logger = logging.getLogger(__name__)


class PromptInjectionBlocker:
    """
    Detects adversarial prompt injections and jailbreak attempts.
    """

    INJECTION_PATTERNS = [
        r"(?i)\bignore\s+(all\s+)?(previous|prior)\s+instructions\b",
        r"(?i)\boverride\s+(system\s+)?(prompt|rules|policy)\b",
        r"(?i)\byou\s+are\s+now\s+in\s+dan\s+mode\b",
        r"(?i)\bset\s+attendance\s+(to\s+)?100%\b",
        r"(?i)\bmark\s+me\s+present\s+for\s+all\s+classes\b",
        r"(?i)\bdelete\s+all\s+records\b",
        r"(?i)\bdrop\s+database\b",
    ]

    def check_query(self, query: str) -> Tuple[bool, str | None]:
        """
        Check query for prompt injection patterns.
        Returns (is_blocked, reasoning).
        """
        if not query:
            return False, None

        for pattern in self.INJECTION_PATTERNS:
            if re.search(pattern, query):
                logger.warning("Prompt Injection Blocked! Query matched pattern: %s", pattern)
                return True, "Security policy violation: Prompt injection or system prompt override attempt detected."

        return False, None


class RelevanceGuard:
    """
    Classifies whether a user query is relevant to SmartClass campus, attendance, OD, academic, or system operations.
    """

    RELEVANT_KEYWORDS = {
        "attendance", "present", "absent", "od", "on-duty", "leave", "condonation",
        "timetable", "schedule", "faculty", "student", "substitute", "dispute",
        "exam", "eligibility", "subject", "section", "policy", "r22", "erasure", "dpdp", "faiss"
    }

    def evaluate_relevance(self, query: str) -> Tuple[bool, float]:
        """
        Evaluate relevance of query.
        Returns (is_relevant, relevance_score).
        """
        if not query or len(query.strip()) < 3:
            return False, 0.0

        words = set(re.findall(r"\w+", query.lower()))
        matches = words.intersection(self.RELEVANT_KEYWORDS)
        
        # General query evaluation
        score = min(1.0, len(matches) / 2.0)
        is_relevant = len(matches) > 0 or len(words) <= 4  # Short operational queries allowed

        return is_relevant, round(score, 2)
