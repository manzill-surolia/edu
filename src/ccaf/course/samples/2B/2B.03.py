"""2B.03 · Building Your First MCP Server in Python

Problem: A real MCP server needs more than one tool function. Its tools share a
database that must open once when the server starts and close when it stops,
even after an error, and every request needs a way to reach it. Over stdio,
stdout carries the protocol, so a stray print would corrupt the stream.

Solution: A complete small server, installed with `pip install mcp`. A lifespan
opens a (fake) database when the server starts and closes it in a `finally`
when it stops, and tools reach it through the Context; logs go to stderr. A
typical project keeps the MCPServer and its tools in server.py, lists mcp in
pyproject.toml, and tests with an in-process Client, as the --demo mode does.

Flow:
  Startup:  open the database -> yield state to requests
  Request:  tool gets the context -> look up the order -> return JSON or a message
  Shutdown: client disconnects -> finally closes the database

Run: pip install mcp, then python 2B.03.py --demo (in-process client); plain
`python 2B.03.py` serves over stdio for a host, such as Claude Desktop, to launch.
"""

# Standard library: asyncio runs the demo, json formats results, sys gives
# stderr and the command-line flags.
import asyncio
import json
import sys
# Typing and helpers for the lifespan (an async context manager) and its state.
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any  # the lifespan state type is left open in Context[...]

# The MCP SDK: the test Client, the server, and the per-request Context.
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver import Context


# Logs a line about the server's life without touching the protocol stream.
def log(message: str) -> None:
    # STDIO RULE: stdout carries the protocol messages, so log to stderr only.
    print(f"[shop] {message}", file=sys.stderr)


# A fake database with the shape of a real one: connect, close and a query.
class FakeDB:
    """Stands in for a real database connection pool."""

    # Starts empty: there is no data until connect() runs.
    def __init__(self) -> None:
        self.orders: dict[str, dict] = {}

    # "Connecting" loads two sample orders; a real pool would open connections here.
    async def connect(self) -> None:
        self.orders = {"A-1001": {"sku": "SKU-7", "status": "backordered"},
                       "A-1002": {"sku": "SKU-3", "status": "shipped"}}

    # Closing drops the data, as a real pool would release its connections.
    async def close(self) -> None:
        self.orders = {}

    # The one query the tool needs: an order, or None if the id is unknown.
    async def get_order(self, order_id: str) -> dict | None:
        return self.orders.get(order_id)


# What the lifespan hands to every request: here just the database.
@dataclass
class AppState:
    db: FakeDB


# LIFESPAN: runs once per server process. Code before `yield` is startup and
# code after it is shutdown; `finally` makes shutdown run even after an error.
@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncIterator[AppState]:
    # Step 1: open the database once, when the server starts.
    db = FakeDB()
    await db.connect()
    log("startup: database connected")  # on stderr, never stdout
    try:
        yield AppState(db=db)  # Step 2: every request can reach this object
    finally:
        # Step 7: shutdown runs here, after an error too, so the database always closes.
        await db.close()
        log("shutdown: database closed")


# The server: a name and version for the handshake, the lifespan, and instructions for hosts.
server = MCPServer("shop", version="1.0.0", lifespan=lifespan,
                   instructions="Order lookups for the online shop.")


# The one tool. ctx isn't part of the input schema: the SDK fills it in per request.
@server.tool()
async def get_order(order_id: str, ctx: Context[AppState, Any]) -> str:
    """Look up an order by id, e.g. A-1001. Returns its SKU and status."""
    # Step 3, CONTEXT: what the lifespan yielded arrives with every request.
    db = ctx.request_context.lifespan_context.db
    order = await db.get_order(order_id)  # Step 4: query the shared database
    return json.dumps(order) if order else f"No order {order_id}."  # Step 5


# The --demo mode: test the server in-process, the way a test suite would.
async def demo() -> None:
    # The in-process client starts the server's lifespan, so the startup and
    # shutdown lines (on stderr) appear around the calls.
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
        print("tools:", [t.name for t in tools])
        # One order that exists and one that doesn't.
        for order_id in ("A-1001", "A-9999"):
            result = await client.call_tool("get_order", {"order_id": order_id})
            print(f"get_order({order_id}) -> {result.content[0].text}")
    # Step 6: leaving the block disconnects, which ends the lifespan (step 7).


# Pick the mode from the command line: the demo client, or serve for a host.
if __name__ == "__main__":
    if "--demo" in sys.argv:
        asyncio.run(demo())  # in-process client, no subprocess
    else:
        # TRANSPORT: stdio, for a local host that starts this file as a subprocess:
        #   {"mcpServers": {"shop": {"command": "python", "args": ["2B.03.py"]}}}
        # For a remote server use server.run(transport="streamable-http",
        # port=8000) instead; clients then connect to http://<host>:8000/mcp.
        server.run(transport="stdio")
