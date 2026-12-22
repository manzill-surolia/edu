"""
Topic 4.5 · Building MCP servers — defining and exposing tools
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - With the Python SDK, a tool is a typed function: the function name becomes the tool name, the
    docstring becomes the description, and the type hints become the input schema.
  - So the 4.1/4.2 rules apply to docstrings and type hints: describe when to use it, constrain types
    (Literal -> enum, Annotated Field -> min/max/pattern).
  - Shared state (DB pools, clients) opens once in a lifespan, not per call.
  - Over stdio, stdout IS the protocol: log to stderr only, never print().
  - Errors: raise ToolError with an actionable message (the SDK returns it as an is_error result the model
    reads). Other exceptions are masked as "Error executing tool", so the model can't recover.

KEY IDEAS
  - Annotations (readOnlyHint, destructiveHint, idempotentHint on the wire; read_only_hint etc. in
    Python) tell the host which tools are safe to auto-approve. They are hints, not enforcement:
    the host still decides.
  - Keep tools coarse enough to be useful (lookup_order), not thin wrappers over every REST endpoint.

RUN
  python tools_server.py --offline   call the tool functions directly (no mcp package needed)
  python tools_server.py --demo      list and call the tools through the SDK's in-process Client (pip install mcp)
  python tools_server.py             serve over stdio for a host (pip install mcp)
  claude mcp add orders -- python tools_server.py   register it with Claude Code
"""
import sys
from typing import Annotated, Literal

try:  # pydantic ships with mcp; the offline demo works without it
    from pydantic import Field
except ImportError:  # pragma: no cover
    def Field(**_kw):  # type: ignore[no-redef]
        return None

# ToolError is the SDK's "expected failure": its message reaches the model as an
# is_error result. Any OTHER exception is masked as "Error executing tool ..."
# (so stack traces and secrets never leak), which leaves the model guessing.
try:
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # offline: a stand-in with the same meaning
    class ToolError(Exception):  # type: ignore[no-redef]
        pass

# ---------------------------------------------------------------------------
# A fake "database". In a real server this is opened in the lifespan below and
# reached through the request context.
# ---------------------------------------------------------------------------
ORDERS = {
    "ORD-004211": {"status": "shipped", "carrier": "DHL", "email": "jane@example.com", "total_cents": 4999},
    "ORD-004212": {"status": "processing", "carrier": None, "email": "raj@example.com", "total_cents": 1250},
}
REFUNDS: dict[str, dict] = {}


def log(msg: str) -> None:
    # stderr, never stdout: over stdio, one stray print corrupts the JSON-RPC stream.
    print(f"[orders] {msg}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Tool 1: read-only lookup.
# Annotated[..., Field(pattern=...)] becomes "pattern" in the generated JSON
# schema; Literal[...] becomes an enum. The docstring is the description the
# model reads, so it says when to use the tool and what it returns.
# ---------------------------------------------------------------------------
def lookup_order(
    order_id: Annotated[str, Field(pattern=r"^ORD-[0-9]{6}$", description="Order number, e.g. ORD-004211")],
    detail: Literal["summary", "full"] = "summary",
) -> dict:
    """Get an order's status and carrier by order number. Use it whenever the user mentions an
    order number. Read-only. Returns status, carrier and, with detail='full', the total."""
    order = ORDERS.get(order_id)
    if order is None:
        # A clear, actionable message, raised as ToolError so the model sees this exact text.
        raise ToolError(f"Order {order_id} not found. Ask the user to check the number.")
    out = {"order_id": order_id, "status": order["status"], "carrier": order["carrier"]}
    if detail == "full":
        out["total_cents"] = order["total_cents"]
    return out


# ---------------------------------------------------------------------------
# Tool 2: a write, made idempotent (topic 4.3): refunding twice returns the
# first refund. The destructive annotation lets hosts ask the user first.
# ---------------------------------------------------------------------------
def refund_order(
    order_id: Annotated[str, Field(pattern=r"^ORD-[0-9]{6}$")],
    reason: Literal["damaged", "late", "wrong_item", "other"],
) -> dict:
    """Refund an order in full. Use only after the user has asked for a refund and confirmed the
    order number. Do NOT use it to check status; use lookup_order. Safe to retry: a second call
    returns the existing refund."""
    if order_id in REFUNDS:
        return {**REFUNDS[order_id], "already_refunded": True}
    if order_id not in ORDERS:
        raise ToolError(f"Order {order_id} not found.")
    REFUNDS[order_id] = {"order_id": order_id, "refunded_cents": ORDERS[order_id]["total_cents"], "reason": reason}
    log(f"refunded {order_id}")
    return REFUNDS[order_id]


# ---------------------------------------------------------------------------
# Registering the functions with an MCP server (MCPServer, mcp 2.x). Kept in a
# function so this file imports without the mcp package.
# The lifespan opens shared resources once per server process and closes them
# in finally, even after an error; a tool reaches what it yielded through
# ctx.request_context.lifespan_context. Annotations are snake_case in 2.x.
# ---------------------------------------------------------------------------
def build_server():
    from contextlib import asynccontextmanager

    from mcp.server import MCPServer
    from mcp.types import ToolAnnotations

    @asynccontextmanager
    async def lifespan(_server):
        log("opening database pool")
        try:
            yield {"db": ORDERS}
        finally:
            log("closing database pool")

    server = MCPServer("orders", version="1.0.0", lifespan=lifespan, log_level="WARNING")
    server.tool(annotations=ToolAnnotations(read_only_hint=True))(lookup_order)
    server.tool(annotations=ToolAnnotations(destructive_hint=True, idempotent_hint=True))(refund_order)
    return server


# ---------------------------------------------------------------------------
# --demo: test the real server with the SDK's in-process Client. No process,
# no transport: Client(server) connects straight to the server object, runs
# initialize, and calls tools exactly as a host would. This is how you unit
# test an MCP server.
# ---------------------------------------------------------------------------
async def demo() -> None:
    from mcp import Client

    async with Client(build_server()) as client:
        for tool in (await client.list_tools()).tools:
            print(f"tool {tool.name}: annotations={tool.annotations}")
            print(f"  input_schema={tool.input_schema}")
        ok = await client.call_tool("lookup_order", {"order_id": "ORD-004211", "detail": "full"})
        print("lookup_order ->", ok.content[0].text, "| is_error:", ok.is_error)
        bad = await client.call_tool("lookup_order", {"order_id": "ORD-999999"})
        print("missing order ->", bad.content[0].text, "| is_error:", bad.is_error)


if __name__ == "__main__":
    if "--offline" in sys.argv:
        print(lookup_order("ORD-004211", "full"))
        print(refund_order("ORD-004211", "damaged"))
        print(refund_order("ORD-004211", "damaged"))  # retried: no second refund
        try:
            lookup_order("ORD-999999")
        except ToolError as e:
            print("error result:", e)
    elif "--demo" in sys.argv:
        import asyncio

        asyncio.run(demo())
    else:
        build_server().run(transport="stdio")
