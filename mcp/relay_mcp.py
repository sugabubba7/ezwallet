"""Relay MCP server (local, stdio). Lets Claude Desktop, Claude Code or Cursor ask Relay two things:

  * get_latest_handoff   - the summary the Relay browser extension built from your latest AI chat.
  * list_chat_summaries  - your saved chat list from the Relay backend (title, tags, message count).

Zero retention: the handoff lives only in this process's memory. It arrives from the extension over
127.0.0.1 (only if you turned on "Share with local MCP" in the extension popup) and vanishes when this
server stops. Nothing is written to disk and nothing is sent to the Relay server.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
from mcp.server.fastmcp import FastMCP

BRIDGE_HOST = "127.0.0.1"  # never 0.0.0.0: only this computer can reach the bridge
BRIDGE_PORT = int(os.environ.get("RELAY_BRIDGE_PORT", "8765"))
MAX_BODY = 64 * 1024
API_URL = os.environ.get("RELAY_API_URL", "http://localhost:8000").rstrip("/")

log = logging.getLogger("relay-mcp")  # stdout belongs to the MCP protocol, so logs go to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="relay-mcp: %(message)s")

_handoff: dict | None = None
_lock = threading.Lock()


def set_handoff(data: dict) -> None:
    global _handoff
    with _lock:
        _handoff = {
            "source": str(data.get("source", ""))[:60],
            "title": str(data.get("title", ""))[:200],
            "message_count": int(data.get("message_count") or 0),
            "summary": str(data.get("summary", ""))[:20000],
            "received_at": time.time(),
        }


def get_handoff() -> dict | None:
    with _lock:
        return dict(_handoff) if _handoff else None


class Bridge(BaseHTTPRequestHandler):
    """Receives the summary from the extension's service worker. Accepts only requests whose
    Origin is a browser extension, so a web page cannot plant text for your AI tools to read."""

    def log_message(self, *args):  # silence the default stderr line per request
        pass

    def _reply(self, code: int, body: dict | None = None):
        payload = json.dumps(body or {}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        if not (self.headers.get("Origin") or "").startswith("chrome-extension://"):
            return self._reply(403, {"error": "extension only"})
        if self.path != "/handoff":
            return self._reply(404)
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_BODY:
                return self._reply(413)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not data.get("summary"):
                return self._reply(400)
        except (ValueError, TypeError):
            return self._reply(400)
        set_handoff(data)
        self._reply(200, {"ok": True})


def start_bridge() -> ThreadingHTTPServer | None:
    try:
        server = ThreadingHTTPServer((BRIDGE_HOST, BRIDGE_PORT), Bridge)
    except OSError:
        log.warning("port %s is busy (another Relay MCP server running?); handoff will be empty here", BRIDGE_PORT)
        return None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("listening for the extension on http://%s:%s", BRIDGE_HOST, BRIDGE_PORT)
    return server


mcp = FastMCP("relay")


@mcp.tool()
def get_latest_handoff() -> str:
    """Summary of the user's most recent chat with another AI tool, recorded by the Relay browser extension.
    Use it as background context. Empty if the extension has not shared anything this session."""
    h = get_handoff()
    if not h:
        return (
            "No handoff yet. In the Relay extension popup turn on 'Share with local MCP', "
            "then chat on any supported AI site."
        )
    age = int(time.time() - h["received_at"])
    return f"From {h['source'] or 'another AI'} ({h['message_count']} messages, {age}s ago):\n\n{h['summary']}"


def _token() -> str:
    """RELAY_TOKEN if set, otherwise log in with RELAY_USERNAME / RELAY_PASSWORD."""
    if os.environ.get("RELAY_TOKEN"):
        return os.environ["RELAY_TOKEN"]
    user, pw = os.environ.get("RELAY_USERNAME"), os.environ.get("RELAY_PASSWORD")
    if not (user and pw):
        raise RuntimeError("Set RELAY_TOKEN, or RELAY_USERNAME and RELAY_PASSWORD, in the MCP server's env.")
    r = httpx.post(f"{API_URL}/api/v1/auth/login", json={"username": user, "password": pw}, timeout=60)
    r.raise_for_status()
    return r.json()["token"]


@mcp.tool()
def list_chat_summaries(limit: int = 20) -> str:
    """The user's saved chat list from Relay: title, model, tags, message count, last update.
    Metadata only; Relay never stores the conversations themselves."""
    try:
        r = httpx.get(f"{API_URL}/api/v1/chats", headers={"Authorization": f"Bearer {_token()}"}, timeout=60)
        r.raise_for_status()
    except (httpx.HTTPError, RuntimeError) as e:
        return f"Could not reach Relay: {e}"
    chats = r.json().get("chats", [])[: max(1, min(limit, 100))]
    if not chats:
        return "No saved chat summaries."
    return "\n".join(
        f"- {c['title']} ({c['model']}, {c['message_count']} messages, {c['updated_at']})"
        + (f" tags: {', '.join(c['tags'])}" if c.get("tags") else "")
        for c in chats
    )


if __name__ == "__main__":
    start_bridge()
    mcp.run()  # stdio
