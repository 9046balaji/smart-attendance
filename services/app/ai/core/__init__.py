"""
app.ai.core — Core AI platform infrastructure package.
"""

from .checkpointer import close_checkpointer_pool, get_checkpointer

__all__ = ["close_checkpointer_pool", "get_checkpointer"]
