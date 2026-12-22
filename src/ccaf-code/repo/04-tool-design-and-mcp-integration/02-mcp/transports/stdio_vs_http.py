"""
Topic 4.8 · MCP transport mechanisms — stdio vs. Streamable HTTP
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - stdio: the host starts the server as a child process and speaks newline-delimited JSON-RPC over its
    stdin/stdout. Local, one client per process, no network, no auth layer, credentials via env vars.
  - Streamable HTTP: the server is a long-running web service at one endpoint (e.g. /mcp). The client
    POSTs JSON-RPC; the server answers with JSON or an SSE stream; an Mcp-Session-Id header ties the
    requests of one session together. Remote, many clients, needs auth (OAuth) and TLS.
  - The older HTTP+SSE transport (two endpoints) is deprecated; choose Streamable HTTP for new servers.
  - Choosing: local tool for one developer -> stdio; shared team/SaaS service -> Streamable HTTP.

KEY IDEAS
  - The messages are identical on both transports; only the framing and the connection differ. A server
    written with the SDK switches with one argument: run(transport="stdio" | "streamable-http").
  - stdio pitfall: anything printed to stdout corrupts the stream. Log to stderr.
  - HTTP pitfalls: validate the Origin header (DNS-rebinding), bind to localhost when local, require auth.
  - Distractor: "stdio is faster so use it for the shared company server". stdio can't be shared over a
    network at all; each user would run their own copy.

RUN
  python stdio_vs_http.py          offline: print the same request framed for each transport
  python stdio_vs_http.py --serve-http    serve ../server/tools_server.py tools on http://127.0.0.1:8765/mcp
  python stdio_vs_http.py --http-client   in a second terminal: connect to it and call a tool (pip install mcp)
  See .mcp.json in this folder for how Claude Code is told about each kind.
"""
import json
import os
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# One JSON-RPC request, the same on both transports.
# ---------------------------------------------------------------------------
REQUEST = {"jsonrpc": "2.0", "id": 7, "method": "tools/call",
           "params": {"name": "lookup_order", "arguments": {"order_id": "ORD-004211"}}}
RESPONSE = {"jsonrpc": "2.0", "id": 7,
            "result": {"content": [{"type": "text", "text": "{\"status\": \"shipped\"}"}], "isError": False}}


def stdio_frame(msg: dict) -> bytes:
    # stdio framing: one JSON object per line, UTF-8, no embedded newlines. That's all.
    # The host writes requests to the child's stdin and reads responses from its stdout.
    return (json.dumps(msg, separators=(",", ":")) + "\n").encode()


def http_exchange(msg: dict, session: str | None) -> str:
    # Streamable HTTP framing: an HTTP POST to the single MCP endpoint. The Accept header says the client
    # takes either a plain JSON answer or an SSE stream (used when the server sends progress
    # notifications before the result). After initialize, every request repeats the session id.
    body = json.dumps(msg)
    headers = [
        "POST /mcp HTTP/1.1",
        "Host: mcp.example.com",
        "Content-Type: application/json",
        "Accept: application/json, text/event-stream",
        "Authorization: Bearer <access token from the OAuth flow>",
        "MCP-Protocol-Version: 2025-06-18",
    ]
    if session:
        headers.append(f"Mcp-Session-Id: {session}")
    request = "\n".join(headers) + f"\n\n{body}"
    # A streamed answer: SSE events, the last one carrying the JSON-RPC result.
    progress = {"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": 7, "progress": 50, "total": 100}}
    reply = ("HTTP/1.1 200 OK\nContent-Type: text/event-stream\n\n"
             f"event: message\ndata: {json.dumps(progress)}\n\n"
             f"event: message\ndata: {json.dumps(RESPONSE)}\n")
    return request + "\n\n---- server replies ----\n" + reply


# ---------------------------------------------------------------------------
# A side-by-side table for revision.
# ---------------------------------------------------------------------------
COMPARISON = [
    ("Who starts the server", "the host, as a child process", "it runs on its own (a web service)"),
    ("Clients per server", "one", "many, each with its own session"),
    ("Reach", "same machine", "network / internet"),
    ("Auth", "none at the protocol level; env vars for secrets", "OAuth 2.1 bearer tokens; TLS"),
    ("Framing", "newline-delimited JSON on stdin/stdout", "HTTP POST; JSON or SSE reply"),
    ("Session", "the process lifetime", "Mcp-Session-Id header; DELETE ends it"),
    ("Config in .mcp.json", "\"command\" + \"args\" + \"env\"", "\"type\": \"http\" + \"url\" + \"headers\""),
    ("Main pitfall", "printing to stdout", "no Origin check / no auth / binding 0.0.0.0"),
]


PORT = int(os.environ.get("MCP_PORT", "8765"))


def serve_http() -> None:
    # The same server object as the stdio one; only the transport changes. In mcp 2.x the HTTP options
    # are arguments to run(); the endpoint path defaults to /mcp.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
    from tools_server import build_server

    # 127.0.0.1: local only. For remote use, put TLS and auth (MCPServer's auth/token_verifier) in front.
    build_server().run(transport="streamable-http", host="127.0.0.1", port=PORT)


async def http_client_demo(url: str = f"http://127.0.0.1:{PORT}/mcp") -> None:
    # The client half of Streamable HTTP (mcp 2.x name: streamable_http_client; v1 spelled it
    # streamablehttp_client). The high-level Client takes the transport and does the rest.
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    async with Client(streamable_http_client(url)) as client:
        print("over HTTP:", [t.name for t in (await client.list_tools()).tools])
        res = await client.call_tool("lookup_order", {"order_id": "ORD-004211"})
        print("lookup_order ->", res.content[0].text)


if __name__ == "__main__":
    if "--serve-http" in sys.argv:
        serve_http()
    elif "--http-client" in sys.argv:
        import asyncio

        asyncio.run(http_client_demo())
    else:
        print("== stdio: bytes written to the server's stdin")
        print(stdio_frame(REQUEST))
        print("\n== Streamable HTTP: one request/response")
        print(http_exchange(REQUEST, session="3f2c9a1e"))
        print("\n== comparison")
        for row in COMPARISON:
            print(f"  {row[0]:22} | stdio: {row[1]:48} | HTTP: {row[2]}")
