"""
SmartClass Common Library
========================

Shared utilities for SmartClass Attendance System agents.
"""

__version__ = "1.1.0"
__author__ = "SmartClass Team"

from .faiss_search import FAISSIndex
from .logging import setup_agent_logging

__all__ = ["FAISSIndex", "setup_agent_logging"]
