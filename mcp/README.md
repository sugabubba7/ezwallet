# Relay MCP server (local)

Lets Claude Desktop, Claude Code or Cursor ask Relay for context. Runs on your computer over stdio.

Tools:
- `get_latest_handoff`: the summary the Relay extension built from your latest AI chat.
- `list_chat_summaries`: your saved chat list from the Relay backend (metadata only).

## Setup
```bash
cd mcp && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```
Claude Code: `claude mcp add relay -e RELAY_USERNAME=NYUgrader -e RELAY_PASSWORD=... -- $PWD/.venv/bin/python $PWD/relay_mcp.py`
Claude Desktop / Cursor: add the same command and env to their MCP config.
Env: `RELAY_API_URL` (default http://localhost:8000), then `RELAY_TOKEN` or `RELAY_USERNAME` + `RELAY_PASSWORD`.

Then, in the extension popup, tick **Share with local MCP**.

## How the handoff travels, and the rules
- The extension posts the anonymized summary to `127.0.0.1:8765` (this computer only). Off by default.
- The server accepts only requests from a browser extension, so a web page cannot plant text.
- The summary is held in this process's memory only: never written to disk, never sent to the Relay server, gone when the server stops.
- Only one server can own port 8765 (set `RELAY_BRIDGE_PORT` to change it). A second one starts but has no handoff.
- The vault is not exposed here.
