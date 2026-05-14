"""TrustyAI Agent MCP Server."""

from fastmcp import FastMCP

__version__ = "0.1.0"

# Shared MCP instance
mcp = FastMCP("trustyai-agent")

__all__ = ["mcp", "__version__"]
