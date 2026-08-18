"""
Checkpointing Helper for LangGraph Agents in SmartClass.

Provides AsyncPostgresSaver initialization and thread/session checkpoint retrieval
for stateful agent workflows. Delegates to app.ai.core.checkpointer.
"""

import logging
from typing import Any
from app.ai.core.checkpointer import get_checkpointer, get_connection_string

logger = logging.getLogger(__name__)


async def get_postgres_saver() -> Any:
    """
    Backward-compatible wrapper returning AsyncPostgresSaver or MemorySaver.
    """
    async with get_checkpointer() as saver:
        return saver
