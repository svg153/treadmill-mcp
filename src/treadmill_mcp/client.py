"""HTTP client for the treadmill-dashboard API."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class TreadmillApiError(RuntimeError):
    """The treadmill dashboard API returned an error."""


class TreadmillApiClient:
    def __init__(self, base_url: str, timeout: float = 8.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            detail = ""
            try:
                payload = json.loads(err.read().decode("utf-8", "replace"))
                detail = payload.get("error", "")
            except (json.JSONDecodeError, AttributeError):
                detail = ""
            raise TreadmillApiError(
                f"treadmill API HTTP {err.code}" + (f": {detail}" if detail else "")
            ) from err
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise TreadmillApiError(f"treadmill API unreachable: {err}") from err
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError as err:
            raise TreadmillApiError("unexpected treadmill API response") from err
        if not isinstance(payload, dict):
            raise TreadmillApiError("unexpected treadmill API response type")
        return payload

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request("GET", path, params=params)

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", path, body=body)
