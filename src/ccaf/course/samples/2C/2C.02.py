"""2C.02 · StreamableHTTP Transport — Remote Servers and Production Deployment

Problem: A stdio server lives on the user's own machine. A shared shop server
has to be reachable by URL from many clients, and once it runs as several
replicas behind a load balancer, any state it keeps per client forces the
balancer to send each client back to the same replica.

Solution: Run the shop server as an HTTP service. Clients POST JSON-RPC messages
to one URL (/mcp), and the server answers with JSON, or with a server-sent
events (SSE) stream when it has progress or other messages to send before the
result. The demo starts the server on a free local port, connects clients by
URL, and compares session mode (an Mcp-Session-Id that needs sticky routing)
with stateless mode (any replica can answer any request).

Flow:
  Server:  pick a free port -> build the HTTP app -> yield the /mcp URL -> stop gracefully
  Clients: connect by URL -> list and call tools -> print the session id
  Modes:   session mode first -> then stateless mode

Run: pip install mcp, then python 2C.02.py (it starts and stops its own server on
127.0.0.1).
"""

# Standard library: asyncio runs everything, contextlib builds the server helper,
# socket finds a free port, and AsyncIterator types that helper.
import asyncio
import contextlib
import socket  # to bind port 0 and let the OS choose a free port
from collections.abc import AsyncIterator

# uvicorn serves the HTTP app; the MCP SDK provides the client, server and Context.
import uvicorn
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver import Context  # gives a tool the request's headers

# The shop's data.
ORDERS = {"A-1001": {"sku": "SKU-7", "qty": 2, "status": "backordered"}}  # order id -> order
STOCK = {"SKU-7": {"on_hand": 0, "restock_date": "2026-10-14"}}  # SKU -> stock level

# The same kind of server as over stdio: the transport is chosen when it is served.
server = MCPServer("shop-http", version="1.0.0", log_level="WARNING")


# Order lookup, returning a dict (structured content).
@server.tool()
def get_order(order_id: str) -> dict[str, str | int]:
    """Look up an order by id, e.g. A-1001. Returns the SKU, quantity and status."""
    return ORDERS.get(order_id, {"error": f"no order {order_id}"})


# Stock lookup for a SKU.
@server.tool()
def check_stock(sku: str) -> dict[str, str | int]:
    """Check stock for a SKU, e.g. SKU-7. Returns units on hand and restock date."""
    return STOCK.get(sku, {"error": f"no SKU {sku}"})


# Reports what arrived with this HTTP request, to compare the two modes.
@server.tool()
def connection_info(ctx: Context) -> dict[str, str | None]:
    """Report the protocol version and session id this request arrived with."""
    # A diagnostic for the demo: it shows what a load balancer in front would see.
    headers = ctx.headers or {}
    return {"protocol": ctx.protocol_version,
            "session_id": headers.get("mcp-session-id")}  # None when there is no session


# Starts the server in one mode for the length of an `async with` block.
@contextlib.asynccontextmanager
async def serve_http(stateless: bool) -> AsyncIterator[str]:
    """Run the server on 127.0.0.1 on a free port, yield its URL, stop it on exit."""
    # Step 1: bind a socket first, so the port is known before the server starts.
    sock = socket.create_server(("127.0.0.1", 0))  # port 0: the OS picks a free port
    # STATELESS vs SESSION. These modes matter for clients on the 2025 protocol,
    # which open with an initialize handshake. In session mode the server hands
    # the client an Mcp-Session-Id and keeps its state in this process, so a load
    # balancer must send that client back to the same replica (sticky routing).
    # With stateless_http=True nothing is kept between requests, so any replica can
    # answer any request. Add json_response=True to answer with plain JSON, not SSE.
    # On the 2026-07-28 protocol every POST is self-contained in both modes.
    app = server.streamable_http_app(stateless_http=stateless)  # Step 2: an ASGI app
    web = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    task = asyncio.create_task(web.serve(sockets=[sock]))  # serve in the background
    # Wait until uvicorn is accepting connections before handing out the URL.
    while not web.started:
        if task.done():  # startup failed: surface the error
            task.result()
        await asyncio.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"  # Step 3: one URL for all
    finally:
        web.should_exit = True  # Step 4, graceful: finish open requests, then stop
        await task


# One client session against the server's URL, in the given protocol mode.
async def use_shop(url: str, mode: str) -> None:
    # Step 5, CLIENT BY URL: "auto" speaks the newest protocol the server supports;
    # "legacy" forces the 2025 initialize handshake, as an older client would.
    async with Client(url, mode=mode) as client:
        # Step 6: each call is an HTTP POST to the same /mcp URL.
        tools = [t.name for t in (await client.list_tools()).tools]
        order = await client.call_tool("get_order", {"order_id": "A-1001"})
        conn = await client.call_tool("connection_info", {})
        # Pull out the two fields worth comparing across modes.
        status = (order.structured_content or {}).get("status")
        session = (conn.structured_content or {}).get("session_id")
        # Step 7: the session id is set only for a 2025 client in session mode.
        print(f"  {client.protocol_version} client: {len(tools)} tools, "
              f"A-1001 is {status}, session id {session}")
    # Leaving the block ends the session; a 2025 session client sends DELETE.


# Run the server in each mode, and connect a new and an old client to it.
async def main() -> None:
    # PRODUCTION: the demo serves plain HTTP on 127.0.0.1. A real deployment puts
    # TLS in front (a load balancer or reverse proxy that terminates HTTPS),
    # requires an OAuth 2.1 bearer token on every request (2C.06), and runs
    # several replicas behind the balancer. 2026-07-28 clients also send
    # Mcp-Method and Mcp-Name headers, so a gateway can route or rate-limit by
    # tool without parsing the body.
    for stateless in (False, True):  # Step 8: session mode, then Step 9: stateless
        print(f"{'stateless' if stateless else 'session'} mode "
              f"(stateless_http={stateless})")
        # Steps 1-4 start the server; steps 5-7 run once per client mode.
        async with serve_http(stateless) as url:
            print(f"  serving {url}")
            for mode in ("auto", "legacy"):  # a new client, then an old one
                await use_shop(url, mode)
        print("  server stopped")


# Instead of your own client, the Claude API can be the MCP client.
def ask_claude_via_connector(public_url: str, token: str) -> str:
    """Not called by the demo. Once the server has a public HTTPS URL, the Claude
    API can connect to it for you (the MCP connector). Anthropic's servers make
    the connection, so a 127.0.0.1 URL will not work."""
    import anthropic  # only this function needs the anthropic package

    # One request: Anthropic connects to the server, lists its tools and runs them.
    response = anthropic.Anthropic().beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=16000,
        betas=["mcp-client-2025-11-20"],  # the MCP connector is a beta feature
        # Where the server is and the bearer token to send it.
        mcp_servers=[{"type": "url", "url": public_url, "name": "shop",
                      "authorization_token": token}],
        tools=[{"type": "mcp_toolset", "mcp_server_name": "shop"}],  # both halves
        messages=[{"role": "user", "content": "When will order A-1001 arrive?"}],
    )
    # The tool calls happened on Anthropic's side; anything but end_turn is a problem.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return "".join(b.text for b in response.content if b.type == "text")


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
