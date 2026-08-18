"""
app.ai.core — Core AI platform infrastructure package.
"""

from .checkpointer import get_checkpointer, close_checkpointer_pool

__all__ = ["get_checkpointer", "close_checkpointer_pool"]
