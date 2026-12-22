# transports/ · stdio vs. Streamable HTTP

- `stdio_vs_http.py` (4.8): one `tools/call` request shown as stdio bytes and as an HTTP exchange with an SSE
  reply, plus a comparison table. `--serve-http` serves the orders tools on `http://127.0.0.1:8765/mcp`
  (`MCP_PORT` changes the port); `--http-client`, in a second terminal, connects with `streamable_http_client`
  and calls a tool.
- `.mcp.json`: how Claude Code is told about servers of each kind. In a real project this file sits at the
  repository root and is committed, so the whole team gets the same servers (Claude Code asks each person
  to approve project servers the first time). The paths assume this domain folder is the project root.

Reading `.mcp.json`:

- `orders` and `docs` are **stdio** servers: `command` + `args`, started by Claude Code as child processes.
  `env` passes settings to the process; `${ORDERS_DB_URL:-sqlite:///orders.db}` expands an environment
  variable with a default, so no secret is ever written in the file.
- `orders-remote` is a **Streamable HTTP** server: `"type": "http"` + `url`. The `Authorization` header is
  built from `${ORDERS_MCP_TOKEN}`, read from the user's environment at start-up. (Servers that support
  OAuth can skip the header: run `/mcp` in Claude Code to sign in.)
- Other scopes: `claude mcp add --scope local` (default, just you, this project) and `--scope user` (you,
  every project) keep servers out of the shared file.
