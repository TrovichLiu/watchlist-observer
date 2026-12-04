"""Minimal Streamable HTTP MCP client for ComeIn."""

from __future__ import annotations

import json
from typing import Any

import httpx


class ComeInMCPError(RuntimeError):
    pass


class ComeInMCPClient:
    def __init__(self, url: str, api_key: str, timeout: float = 90.0) -> None:
        if not api_key:
            raise ComeInMCPError("COMEIN_MCP_KEY is not set")
        self.url = url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._request_id = 0
        self._initialized = False

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "x-mcp-key": self.api_key,
        }

    def _parse_body(self, text: str) -> dict[str, Any]:
        text = text.strip()
        if not text:
            return {}
        if text.startswith("{") or text.startswith("["):
            return json.loads(text)
        # SSE fallback
        data_lines: list[str] = []
        for line in text.splitlines():
            if line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            return json.loads(data_lines[-1])
        raise ComeInMCPError(f"Unrecognized MCP response: {text[:300]}")

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(self.url, headers=self._headers(), content=json.dumps(payload))
            resp.raise_for_status()
            if not resp.content:
                return {}
            return self._parse_body(resp.text)

    def initialize(self) -> None:
        self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "watchlist-observer", "version": "0.1.0"},
                },
            }
        )
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except Exception:
            # Some servers return empty/202; ignore.
            pass
        self._initialized = True

    def ensure_ready(self) -> None:
        if not self._initialized:
            self.initialize()

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        self.ensure_ready()
        result = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            }
        )
        if "error" in result:
            raise ComeInMCPError(str(result["error"]))
        payload = result.get("result", result)
        content = payload.get("content") if isinstance(payload, dict) else None
        if isinstance(content, list) and content:
            texts = [c.get("text", "") for c in content if isinstance(c, dict)]
            joined = "\n".join(t for t in texts if t)
            if not joined:
                return payload
            try:
                return json.loads(joined)
            except json.JSONDecodeError:
                return joined
        return payload

    def ping(self) -> bool:
        self.ensure_ready()
        return True
