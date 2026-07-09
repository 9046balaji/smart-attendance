"""
LLM Client Factory — unified model construction with retry logic, caching, and token tracking.

Provides ``get_llm_model()`` to build smolagents Model instances and
``RetryableModel`` wrapper that adds exponential backoff on transient
API failures (429, 503, connection errors).
"""

import os
import time
import logging
import threading
from functools import lru_cache

logger = logging.getLogger(__name__)


# ── Token Tracker ─────────────────────────────────────────────────────────────

class TokenTracker:
    """Thread-safe token usage accumulator for monitoring LLM costs."""
    def __init__(self):
        self._lock = threading.Lock()
        self._total_prompt = 0
        self._total_completion = 0
        self._total_calls = 0

    def record(self, prompt_tokens: int, completion_tokens: int):
        with self._lock:
            self._total_prompt += prompt_tokens
            self._total_completion += completion_tokens
            self._total_calls += 1

    def get_stats(self) -> dict:
        with self._lock:
            return {
                "prompt_tokens": self._total_prompt,
                "completion_tokens": self._total_completion,
                "total_calls": self._total_calls,
            }


token_tracker = TokenTracker()


# ── Retry Wrapper ─────────────────────────────────────────────────────────────

class RetryableModel:
    """
    Transparent wrapper that adds retry-with-backoff around any
    smolagents Model's ``__call__`` method. Also records token usage.

    Only retries on transient errors (rate-limits, server overload).
    Non-retryable errors (auth, validation) are raised immediately.
    """

    _RETRYABLE_PATTERNS = ("429", "rate", "503", "502", "overloaded", "timeout")

    def __init__(self, model, max_retries: int = 3, base_delay: float = 1.0):
        self._model = model
        self._max_retries = max_retries
        self._base_delay = base_delay

    def __call__(self, *args, **kwargs):
        last_exc = None
        for attempt in range(self._max_retries + 1):
            try:
                res = self._model(*args, **kwargs)
                # Try to extract token metrics if available
                try:
                    # Some versions/models update these attributes
                    prompt_tokens = getattr(self._model, "last_input_token_count", 0)
                    completion_tokens = getattr(self._model, "last_output_token_count", 0)

                    if not isinstance(prompt_tokens, int):
                        prompt_tokens = 0
                    if not isinstance(completion_tokens, int):
                        completion_tokens = 0

                    if not prompt_tokens and hasattr(res, "raw_response"):
                        raw = getattr(res, "raw_response", None)
                        if isinstance(raw, dict):
                            usage = raw.get("usage")
                            if isinstance(usage, dict):
                                prompt_tokens = usage.get("prompt_tokens", 0)
                                completion_tokens = usage.get("completion_tokens", 0)
                                if not isinstance(prompt_tokens, int):
                                    prompt_tokens = 0
                                if not isinstance(completion_tokens, int):
                                    completion_tokens = 0

                    if prompt_tokens or completion_tokens:
                        token_tracker.record(prompt_tokens, completion_tokens)
                except Exception as e:
                    logger.debug("Failed to extract token usage: %s", e)
                return res
            except Exception as exc:
                last_exc = exc
                error_str = str(exc).lower()
                is_retryable = any(p in error_str for p in self._RETRYABLE_PATTERNS)
                if is_retryable and attempt < self._max_retries:
                    delay = self._base_delay * (2 ** attempt)
                    logger.warning(
                        "LLM request failed (attempt %d/%d), retrying in %.1fs: %s",
                        attempt + 1,
                        self._max_retries + 1,
                        delay,
                        exc,
                    )
                    time.sleep(delay)
                else:
                    raise
        raise last_exc

    def __getattr__(self, name):
        """Proxy all attribute access to the underlying model."""
        return getattr(self._model, name)


# ── Model Cache Helper ────────────────────────────────────────────────────────

@lru_cache(maxsize=16)
def _get_cached_model(
    model_provider: str,
    api_key: str | None,
    is_vision: bool,
    max_retries: int,
    base_delay: float,
    open_ai_model_id: str | None,
    hf_vision_model: str | None,
    hf_text_model: str | None,
):
    """Internal helper to instantiate and cache smolagents models."""
    try:
        from smolagents import InferenceClientModel, OpenAIServerModel
    except ImportError as e:
        logger.error("smolagents not installed.")
        raise ValueError("Agent framework not installed") from e

    token = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("HF_TOKEN", "")

    if model_provider == "openai" and token:
        model_id = open_ai_model_id or "gpt-4o"
        logger.info("Instantiating OpenAI %s model (cached)", model_id)
        raw_model = OpenAIServerModel(model_id=model_id, api_key=token)
    else:
        model_id = (
            hf_vision_model
            if is_vision
            else hf_text_model
        )
        logger.info("Instantiating HuggingFace model %s (cached)", model_id)
        raw_model = InferenceClientModel(
            model_id=model_id,
            token=token or None,
        )

    return RetryableModel(raw_model, max_retries=max_retries, base_delay=base_delay)


# ── Model Factory ─────────────────────────────────────────────────────────────

def get_llm_model(
    model_provider: str,
    api_key: str | None = None,
    is_vision: bool = False,
):
    """
    Factory to return a cached smolagents Model instance wrapped in retry logic.

    Standardizes models used across SmartClass agents.

    Parameters
    ----------
    model_provider : str
        One of ``"openai"`` or ``"huggingface"`` (or ``"local"``).
    api_key : str, optional
        API key override.
    is_vision : bool
        If True, select a vision-capable model variant.

    Returns
    -------
    RetryableModel
        A retry-wrapped cached smolagents Model instance.
    """
    max_retries = int(os.environ.get("LLM_MAX_RETRIES", "3"))
    base_delay = float(os.environ.get("LLM_RETRY_BASE_DELAY", "1.0"))

    open_ai_model_id = os.environ.get("OPENAI_MODEL_ID", "gpt-4o")
    hf_vision_model = os.environ.get("HF_VISION_MODEL", "Qwen/Qwen2.5-VL-7B-Instruct")
    hf_text_model = os.environ.get("HF_TEXT_MODEL", "Qwen/Qwen2.5-72B-Instruct")

    # We must pass all dependency configurations to the LRU-cached helper
    return _get_cached_model(
        model_provider=model_provider,
        api_key=api_key,
        is_vision=is_vision,
        max_retries=max_retries,
        base_delay=base_delay,
        open_ai_model_id=open_ai_model_id,
        hf_vision_model=hf_vision_model,
        hf_text_model=hf_text_model,
    )
