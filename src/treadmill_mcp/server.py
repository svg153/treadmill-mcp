"""Minimal MCP stdio server implementing the JSON-RPC subset needed for tools."""

from __future__ import annotations

import json
import sys
from typing import Any

from .client import TreadmillApiClient, TreadmillApiError

SERVER_NAME = "treadmill-mcp"
SERVER_VERSION = "0.1.0"
DEFAULT_PROTOCOL_VERSION = "2025-06-18"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "treadmill_status",
        "description": (
            "Read live treadmill status from the local dashboard: connection state, "
            "speed, session totals, active session and daily goal."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "treadmill_summary",
        "description": (
            "Read treadmill statistics and gamification (totals, streak, level, "
            "Camino progress, achievements) for a period."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "enum": ["day", "week", "month", "year", "total"],
                    "default": "day",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "treadmill_sessions",
        "description": "List recent completed treadmill sessions recorded in SQLite.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10}
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "treadmill_pause",
        "description": (
            "Pause the treadmill. Safe action; requires TREADMILL_MCP_ALLOW_CONTROL=1. "
            "Starting the belt is intentionally not exposed."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "treadmill_stop",
        "description": (
            "Stop the treadmill. Safe action; requires TREADMILL_MCP_ALLOW_CONTROL=1. "
            "Starting the belt is intentionally not exposed."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]

# Belt start and speed changes are deliberately never exposed to agents.


class McpServer:
    """JSON-RPC handler for MCP over stdio."""

    def __init__(self, client: TreadmillApiClient, *, allow_control: bool = False) -> None:
        self.client = client
        self.allow_control = allow_control

    def handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        msg_id = message.get("id")
        is_notification = "id" not in message
        if not isinstance(method, str):
            if is_notification:
                return None
            return self._error(msg_id, -32600, "invalid request")
        if is_notification:
            return None
        try:
            if method == "initialize":
                params = message.get("params") or {}
                protocol = params.get("protocolVersion") or DEFAULT_PROTOCOL_VERSION
                return self._result(
                    msg_id,
                    {
                        "protocolVersion": protocol,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                    },
                )
            if method == "ping":
                return self._result(msg_id, {})
            if method == "tools/list":
                return self._result(msg_id, {"tools": TOOLS})
            if method == "tools/call":
                return self._call_tool(msg_id, message.get("params") or {})
            if method in ("resources/list", "prompts/list"):
                key = "resources" if method.startswith("resources") else "prompts"
                return self._result(msg_id, {key: []})
            return self._error(msg_id, -32601, f"method not found: {method}")
        except Exception as err:  # never crash the stdio loop
            return self._error(msg_id, -32603, f"internal error: {err}")

    def _call_tool(self, msg_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return self._tool_error(msg_id, "arguments must be an object")
        try:
            if name == "treadmill_status":
                data = self.client.get("/api/live")
            elif name == "treadmill_summary":
                period = arguments.get("period", "day")
                if period not in ("day", "week", "month", "year", "total"):
                    return self._tool_error(msg_id, f"invalid period: {period}")
                data = self.client.get("/api/summary", {"period": period})
            elif name == "treadmill_sessions":
                limit = arguments.get("limit", 10)
                if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
                    return self._tool_error(msg_id, "limit must be an integer between 1 and 100")
                data = self.client.get("/api/sessions", {"limit": limit})
            elif name in ("treadmill_pause", "treadmill_stop"):
                if not self.allow_control:
                    return self._tool_error(
                        msg_id,
                        "control tools are disabled; set TREADMILL_MCP_ALLOW_CONTROL=1 to allow "
                        "pause/stop",
                    )
                action = "pause" if name == "treadmill_pause" else "stop"
                data = self.client.post("/api/control", {"action": action})
            else:
                return self._tool_error(msg_id, f"unknown tool: {name}")
        except TreadmillApiError as err:
            return self._tool_error(msg_id, str(err))
        return self._result(
            msg_id,
            {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]},
        )

    @staticmethod
    def _result(msg_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    @staticmethod
    def _error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}

    def _tool_error(self, msg_id: Any, message: str) -> dict[str, Any]:
        return self._result(
            msg_id,
            {"content": [{"type": "text", "text": message}], "isError": True},
        )


def run_stdio(server: McpServer) -> None:
    """Serve newline-delimited JSON-RPC messages over stdin/stdout."""
    for raw_line in sys.stdin.buffer:
        line = raw_line.decode("utf-8", "replace").strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as err:
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"parse error: {err}"},
            }
        else:
            if not isinstance(message, dict):
                response = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "invalid request"},
                }
            else:
                response = server.handle_message(message)
        if response is not None:
            sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
            sys.stdout.flush()
