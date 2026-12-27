"""Entry point for the treadmill MCP stdio server."""

from __future__ import annotations

import contextlib
import os
import sys

from .client import TreadmillApiClient
from .server import McpServer, run_stdio


def main() -> int:
    api_url = os.environ.get("TREADMILL_API_URL", "http://127.0.0.1:8766")
    try:
        timeout = float(os.environ.get("TREADMILL_TIMEOUT_S", "8.0"))
    except ValueError:
        timeout = 8.0
    allow_control = os.environ.get("TREADMILL_MCP_ALLOW_CONTROL", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    server = McpServer(
        TreadmillApiClient(api_url, timeout=timeout),
        allow_control=allow_control,
    )
    with contextlib.suppress(KeyboardInterrupt):
        run_stdio(server)
    return 0


if __name__ == "__main__":
    sys.exit(main())
