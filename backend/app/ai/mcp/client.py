"""A small MCP client over streamable HTTP (P26C): JSON-RPC 2.0 `initialize`, `tools/list`, `tools/call`.

Each operation opens its own short session (initialize, notifications/initialized, the call), so nothing is held open
between requests. Replies come back as plain JSON or as a server-sent-event stream; both are read. A `transport`
(httpx transport) can be passed so the mock server and tests need no network."""

import asyncio
import json
from typing import Any

import httpx

PROTOCOL = "2025-06-18"
MAX_REPLY_BYTES = 1_000_000  # P27 (SEC3-5): a server cannot make us hold an unbounded reply in memory
MAX_REPLY_SECONDS = 30  # ... or keep a stream open forever
CLIENT_INFO = {"name": "jb-elite-one", "version": "1.0"}


class McpError(Exception):
    """The server answered with an error, or did not answer."""


def _sse_message(text: str, rid: Any) -> dict | None:
    """The JSON-RPC message with id `rid` in an event-stream body."""
    for block in text.replace("\r\n", "\n").split("\n\n"):
        data = "\n".join(line[5:].lstrip() for line in block.split("\n") if line.startswith("data:"))
        if not data:
            continue
        try:
            msg = json.loads(data)
        except ValueError:
            continue
        for m in (msg if isinstance(msg, list) else [msg]):
            if isinstance(m, dict) and m.get("id") == rid:
                return m
    return None


class McpClient:
    def __init__(self, url: str, headers: dict | None = None, *, timeout: float = 15, transport: httpx.AsyncBaseTransport | None = None):
        self.url = url
        self.headers = {k: v for k, v in (headers or {}).items() if v}
        self.timeout = timeout
        self.transport = transport
        self._id = 0
        self._session: str | None = None
        self.server_info: dict = {}

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
             "MCP-Protocol-Version": PROTOCOL, **self.headers}
        if self._session:
            h["Mcp-Session-Id"] = self._session
        return h

    async def _send(self, http: httpx.AsyncClient, method: str, params: dict | None = None, notify: bool = False) -> Any:
        msg: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self._id += 1
            msg["id"] = self._id
        try:
            r = await asyncio.wait_for(self._read(http, msg), MAX_REPLY_SECONDS)
        except httpx.HTTPError as e:
            raise McpError(f"Could not reach the server: {type(e).__name__}") from e
        except asyncio.TimeoutError:
            raise McpError("The server took too long to answer") from None
        if r.status_code in (401, 403):
            raise McpError(f"The server refused the key ({r.status_code}). Check the key and its permissions.")
        if r.status_code >= 400:
            raise McpError(f"The server answered {r.status_code}: {r.text[:160]}")
        if notify:
            return None
        sid = r.headers.get("mcp-session-id")
        if sid:
            self._session = sid
        ctype = r.headers.get("content-type", "")
        if "text/event-stream" in ctype:
            body = _sse_message(r.text, msg["id"])
        else:
            try:
                body = r.json()
            except ValueError:
                raise McpError("The server did not send JSON") from None
            if isinstance(body, list):
                body = next((m for m in body if isinstance(m, dict) and m.get("id") == msg["id"]), None)
        if not isinstance(body, dict):
            raise McpError("No reply from the server")
        if body.get("error"):
            e = body["error"]
            raise McpError(f"{e.get('message') or 'Error'} ({e.get('code')})")
        return body.get("result")

    async def _read(self, http: httpx.AsyncClient, msg: dict) -> httpx.Response:
        """POST and read the reply with a size cap (the body is dropped when it is over)."""
        async with http.stream("POST", self.url, json=msg, headers=self._headers()) as r:
            buf = bytearray()
            async for chunk in r.aiter_bytes():
                buf += chunk
                if len(buf) > MAX_REPLY_BYTES:
                    raise McpError("The server's reply was too large")
        keep = {k: v for k, v in r.headers.items() if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")}
        return httpx.Response(r.status_code, headers=keep, content=bytes(buf))

    async def _open(self, http: httpx.AsyncClient) -> None:
        res = await self._send(http, "initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": CLIENT_INFO})
        self.server_info = (res or {}).get("serverInfo") or {}
        await self._send(http, "notifications/initialized", notify=True)

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.timeout, transport=self.transport, follow_redirects=False)

    async def initialize(self) -> dict:
        async with self._http() as http:
            await self._open(http)
        return self.server_info

    async def list_tools(self) -> list[dict]:
        out: list[dict] = []
        async with self._http() as http:
            await self._open(http)
            cursor = None
            for _ in range(20):  # pages
                res = await self._send(http, "tools/list", {"cursor": cursor} if cursor else {}) or {}
                out.extend(t for t in res.get("tools") or [] if isinstance(t, dict) and t.get("name"))
                cursor = res.get("nextCursor")
                if not cursor:
                    break
        return out

    async def call_tool(self, name: str, arguments: dict | None = None) -> dict:
        """{ok, text, data}: the tool's text blocks joined, and its structured content when it sent any."""
        async with self._http() as http:
            await self._open(http)
            res = await self._send(http, "tools/call", {"name": name, "arguments": arguments or {}}) or {}
        text = "\n".join(c.get("text", "") for c in res.get("content") or [] if isinstance(c, dict) and c.get("type") == "text")
        return {"ok": not res.get("isError"), "text": text, "data": res.get("structuredContent")}
