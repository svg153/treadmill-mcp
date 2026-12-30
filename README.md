# treadmill-mcp

MCP (Model Context Protocol) stdio server for a treadmill managed by
[`treadmill-dashboard`](https://github.com/svg153/treadmill-dashboard) and a
Home Assistant treadmill integration.

It exposes **read-only status/statistics** and, optionally, **safe pause/stop**
tools for agents. **Starting the belt and changing speed are intentionally not
exposed** to agents or automations.

## Tools

| Tool | Control | Description |
|---|---|---|
| `treadmill_status` | read | Live treadmill state, active session, online flag |
| `treadmill_summary` | read | Totals, streak, level, Camino progress, achievements (`period`: day/week/month/year/total) |
| `treadmill_sessions` | read | Recent completed sessions (`limit` 1–100) |
| `treadmill_pause` | gated | Pause the belt (requires `TREADMILL_MCP_ALLOW_CONTROL=1`) |
| `treadmill_stop` | gated | Stop the belt (requires `TREADMILL_MCP_ALLOW_CONTROL=1`) |

There is no `start` or `speed` tool. Even with control enabled, a human should
remain next to the treadmill; the dashboard itself enforces confirmation and
`safety_key` checks for movement.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `TREADMILL_API_URL` | `http://127.0.0.1:8766` | Base URL of `treadmill-dashboard` |
| `TREADMILL_TIMEOUT_S` | `8.0` | HTTP timeout |
| `TREADMILL_MCP_ALLOW_CONTROL` | unset | Set to `1`/`true` to allow pause/stop tools |

No Home Assistant token is needed here: the MCP server only talks to the local
dashboard API.

## Install

```bash
pip install git+https://github.com/svg153/treadmill-mcp@v0.1.0
```

Or from a clone: `pip install -e .`

### MCP client configuration

```json
{
  "mcpServers": {
    "treadmill": {
      "command": "treadmill-mcp",
      "env": {
        "TREADMILL_API_URL": "http://127.0.0.1:8766"
      }
    }
  }
}
```

Add `"TREADMILL_MCP_ALLOW_CONTROL": "1"` only if you want agents to be able to
pause or stop an active session.

The server uses the standard MCP stdio transport: newline-delimited JSON-RPC
2.0 on stdin/stdout; logs (if any) go to stderr. Implemented with the Python
standard library only.

## Development

```bash
pip install -e ".[dev]"
ruff check .
pytest -q
```

Smoke test over stdio (needs the dashboard running):

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | treadmill-mcp
```

## Prior art

No existing MCP server for Home Assistant treadmills was found when this was
written. The safety model (no start/speed tools; pause/stop opt-in) follows the
same rule used by the companion dashboard: the belt only moves with a human
present and the safety key inserted.

## License

MIT — see [LICENSE](LICENSE).

[![CI](https://github.com/svg153/treadmill-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/svg153/treadmill-mcp/actions/workflows/ci.yml)

## Architecture

```mermaid
flowchart LR
  M[MCP client] -->|tools| S[treadmill-mcp server]
  S -->|read-only status| H[Home Assistant]
  S -->|safe pause/stop| H
```
