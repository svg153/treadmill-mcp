"""MCP server for the treadmill dashboard API."""

from .client import TreadmillApiClient, TreadmillApiError
from .server import McpServer

__all__ = ["McpServer", "TreadmillApiClient", "TreadmillApiError"]
__version__ = "0.1.0"
