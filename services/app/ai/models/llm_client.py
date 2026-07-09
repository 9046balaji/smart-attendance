import os
import logging

logger = logging.getLogger(__name__)

def get_llm_model(model_provider: str, api_key: str | None = None, is_vision: bool = False):
    """
    Factory to return a smolagents Model instance.
    Standardizes models used across SmartClass agents:
    - Enrollment & Diagnostics default to Qwen/Qwen2.5-72B-Instruct.
    - Quality defaults to Qwen/Qwen2.5-VL-7B-Instruct (vision).
    - Can be overridden to use 'openai' / 'gpt-4o'.
    """
    try:
        from smolagents import InferenceClientModel, OpenAIServerModel
    except ImportError as e:
        logger.error("smolagents not installed.")
        raise ValueError("Agent framework not installed") from e

    token = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("HF_TOKEN", "")

    if model_provider == "openai" and token:
        logger.info("Instantiating OpenAI gpt-4o model")
        return OpenAIServerModel(model_id="gpt-4o", api_key=token)
    else:
        model_id = "Qwen/Qwen2.5-VL-7B-Instruct" if is_vision else "Qwen/Qwen2.5-72B-Instruct"
        logger.info("Instantiating HuggingFace model %s", model_id)
        return InferenceClientModel(
            model_id=model_id,
            token=token or None,
        )
