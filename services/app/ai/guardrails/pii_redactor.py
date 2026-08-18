"""
Bi-Directional PII Masking & Redaction Middleware.

Masks sensitive PII tokens (phone numbers, SSNs, credit cards, emails) before LLM submission
and unmasks them in final response generation.
"""

import re
import logging
from typing import Dict, Tuple

logger = logging.getLogger(__name__)


class PIIRedactionMiddleware:
    """
    Bi-directional PII masking engine. Replaces sensitive PII tokens with deterministic placeholders.
    """

    PATTERNS = {
        "EMAIL": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        "PHONE": r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b",
        "CREDIT_CARD": r"\b(?:\d[ -]*?){13,16}\b",
        "SSN": r"\b\d{3}-\d{2}-\d{4}\b",
    }

    def mask(self, text: str) -> Tuple[str, Dict[str, str]]:
        """
        Mask PII tokens in text and return (masked_text, pii_map).
        """
        if not text:
            return text, {}

        masked_text = text
        pii_map: Dict[str, str] = {}
        counter = 1

        for pii_type, pattern in self.PATTERNS.items():
            matches = list(re.finditer(pattern, masked_text))
            # Reverse order replacement to avoid indexing shifts
            for m in reversed(matches):
                val = m.group(0)
                placeholder = f"[PII_{pii_type}_{counter}]"
                pii_map[placeholder] = val
                start, end = m.span()
                masked_text = masked_text[:start] + placeholder + masked_text[end:]
                counter += 1

        if pii_map:
            logger.info("PIIRedactionMiddleware masked %d sensitive PII token(s)", len(pii_map))

        return masked_text, pii_map

    def unmask(self, text: str, pii_map: Dict[str, str]) -> str:
        """
        Restore masked PII tokens from pii_map in text.
        """
        if not text or not pii_map:
            return text

        unmasked_text = text
        for placeholder, original in pii_map.items():
            unmasked_text = unmasked_text.replace(placeholder, original)

        return unmasked_text
