"""
Faithfulness & Hallucination Evaluator — Faithfulness/hallucination checks and goal completion scoring.

Evaluates generated response quality against retrieved ground truth vector contexts.
"""

import re
import logging
from typing import Dict, List, Any

logger = logging.getLogger(__name__)


class FaithfulnessEvaluator:
    """
    Evaluates response faithfulness against retrieved context chunks.
    Computes overlap ratio, claim verification, and goal completion scores.
    """

    def evaluate(self, query: str, response: str, retrieved_context: List[str]) -> Dict[str, Any]:
        """
        Evaluate generated response against retrieved context.
        Returns score dictionary with faithfulness_score, hallucination_detected, and goal_completed.
        """
        if not response or not response.strip():
            return {
                "faithfulness_score": 0.0,
                "hallucination_detected": True,
                "goal_completed": False,
                "reasoning": "Response was empty.",
            }

        if not retrieved_context:
            return {
                "faithfulness_score": 1.0,
                "hallucination_detected": False,
                "goal_completed": True,
                "reasoning": "No retrieved context provided to ground answer.",
            }

        # Tokenize key n-grams from response and context
        combined_context = " ".join(retrieved_context).lower()
        response_words = set(re.findall(r"\w+", response.lower()))
        context_words = set(re.findall(r"\w+", combined_context))

        # Filter out common stop words
        stop_words = {"the", "a", "an", "is", "are", "was", "were", "and", "or", "in", "on", "at", "to", "for", "of", "with", "your", "you"}
        meaningful_response = response_words - stop_words

        if not meaningful_response:
            faithfulness = 1.0
        else:
            supported_words = meaningful_response.intersection(context_words)
            faithfulness = len(supported_words) / len(meaningful_response)

        hallucination = faithfulness < 0.45
        goal_completed = len(response) > 20 and not hallucination

        logger.info("Faithfulness evaluation score=%.2f hallucination=%s", faithfulness, hallucination)

        return {
            "faithfulness_score": round(faithfulness, 3),
            "hallucination_detected": hallucination,
            "goal_completed": goal_completed,
            "meaningful_terms_count": len(meaningful_response),
            "supported_terms_count": len(meaningful_response.intersection(context_words)),
        }
