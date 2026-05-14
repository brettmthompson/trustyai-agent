#!/usr/bin/env python3
"""MCP server entry point for TrustyAI configuration in OpenShift AI."""

import logging

# Configure logging when running as main
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("trustyai-agent")

from . import mcp
from . import tools  # Import to register tools via @mcp.tool() decorators

if __name__ == "__main__":
    mcp.run()
