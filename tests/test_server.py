"""Tests for the MCP JSON-RPC tool server."""

from __future__ import annotations

import json
from typing import Any

from treadmill_mcp.client import TreadmillApiError
from treadmill_mcp.server import McpServer


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.error: Exception | None = None

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append(("GET", path, params))
        if self.error:
            raise self.error
        return {"path": path, "params": params or {}}

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("POST", path, body))
        if self.error:
            raise self.error
        return {"ok": True, "body": body}


def call(server: McpServer, method: str, params: dict[str, Any] | None = None, msg_id: int = 1):
    return server.handle_message(
        {"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}}
    )


def tool(server: McpServer, name: str, arguments: dict[str, Any] | None = None):
    response = call(server, "tools/call", {"name": name, "arguments": arguments or {}})
    assert response is not None
    return response["result"]


def test_initialize_and_tools_list() -> None:
    server = McpServer(FakeClient(), allow_control=False)  # type: ignore[arg-type]
    response = call(server, "initialize", {"protocolVersion": "2025-03-26"})
    assert response["result"]["protocolVersion"] == "2025-03-26"
    assert "tools" in response["result"]["capabilities"]
    assert response["result"]["serverInfo"]["name"] == "treadmill-mcp"

    assert server.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    tools = call(server, "tools/list")["result"]["tools"]
    names = {tool["name"] for tool in tools}
    assert names == {
        "treadmill_status",
        "treadmill_summary",
        "treadmill_sessions",
        "treadmill_pause",
        "treadmill_stop",
    }
    assert "treadmill_start" not in names
    assert not any("speed" in name for name in names)


def test_read_tools() -> None:
    client = FakeClient()
    server = McpServer(client, allow_control=False)  # type: ignore[arg-type]

    result = tool(server, "treadmill_status")
    assert "isError" not in result
    payload = json.loads(result["content"][0]["text"])
    assert payload["path"] == "/api/live"
    assert client.calls[-1] == ("GET", "/api/live", None)

    result = tool(server, "treadmill_summary", {"period": "week"})
    assert json.loads(result["content"][0]["text"])["params"] == {"period": "week"}
    assert client.calls[-1] == ("GET", "/api/summary", {"period": "week"})

    result = tool(server, "treadmill_summary")
    assert json.loads(result["content"][0]["text"])["params"] == {"period": "day"}

    result = tool(server, "treadmill_sessions", {"limit": 5})
    assert json.loads(result["content"][0]["text"])["params"] == {"limit": 5}
    assert client.calls[-1] == ("GET", "/api/sessions", {"limit": 5})


def test_invalid_arguments_and_errors() -> None:
    client = FakeClient()
    server = McpServer(client, allow_control=False)  # type: ignore[arg-type]
    result = tool(server, "treadmill_summary", {"period": "decade"})
    assert result["isError"] is True
    result = tool(server, "treadmill_sessions", {"limit": 0})
    assert result["isError"] is True
    result = tool(server, "treadmill_sessions", {"limit": 101})
    assert result["isError"] is True
    result = tool(server, "treadmill_sessions", {"limit": True})
    assert result["isError"] is True
    result = tool(server, "treadmill_start")
    assert result["isError"] is True
    assert "unknown tool" in result["content"][0]["text"]

    client.error = TreadmillApiError("dashboard offline")
    result = tool(server, "treadmill_status")
    assert result["isError"] is True
    assert "dashboard offline" in result["content"][0]["text"]


def test_control_is_gated() -> None:
    client = FakeClient()
    denied = McpServer(client, allow_control=False)  # type: ignore[arg-type]
    result = tool(denied, "treadmill_pause")
    assert result["isError"] is True
    assert "disabled" in result["content"][0]["text"]
    assert client.calls == []

    allowed = McpServer(client, allow_control=True)  # type: ignore[arg-type]
    result = tool(allowed, "treadmill_pause")
    assert "isError" not in result
    assert client.calls[-1] == ("POST", "/api/control", {"action": "pause"})
    result = tool(allowed, "treadmill_stop")
    assert "isError" not in result
    assert client.calls[-1] == ("POST", "/api/control", {"action": "stop"})


def test_unknown_method_and_invalid_request() -> None:
    server = McpServer(FakeClient(), allow_control=False)  # type: ignore[arg-type]
    response = call(server, "does/not/exist")
    assert response["error"]["code"] == -32601
    assert server.handle_message({"jsonrpc": "2.0", "id": 1})["error"]["code"] == -32600
