"""
Model Context Protocol (MCP) Adapter Layer.

Provides standardized MCP tool schema bindings connecting LangGraph multi-agent workflows
to external tools, services, and databases.
"""

import logging
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)


class MCPToolAdapter:
    """
    Adapter converting internal SmartClass tools into Model Context Protocol (MCP) format.
    """

    def __init__(self, name: str, description: str, handler: Callable):
        self.name = name
        self.description = description
        self.handler = handler

    def get_mcp_schema(self) -> dict[str, Any]:
        """Generate MCP JSON schema definition."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": {},
            },
        }

    def execute(self, **kwargs) -> Any:
        """Execute the tool via MCP protocol invocation."""
        logger.info("Executing MCP Tool: %s with args: %s", self.name, kwargs)
        return self.handler(**kwargs)


class MCPRegistry:
    """
    Central registry for MCP tools available across the enterprise platform.
    """

    def __init__(self):
        self._tools: dict[str, MCPToolAdapter] = {}

    def register(self, name: str, description: str, handler: Callable) -> None:
        adapter = MCPToolAdapter(name, description, handler)
        self._tools[name] = adapter
        logger.info("Registered MCP tool: %s", name)

    def list_mcp_tools(self) -> list[dict[str, Any]]:
        return [adapter.get_mcp_schema() for adapter in self._tools.values()]

    def invoke(self, tool_name: str, **kwargs) -> Any:
        if tool_name not in self._tools:
            raise ValueError(f"MCP tool '{tool_name}' not found in registry")
        return self._tools[tool_name].execute(**kwargs)
