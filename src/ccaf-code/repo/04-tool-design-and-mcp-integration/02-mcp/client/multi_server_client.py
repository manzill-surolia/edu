"""
Topic 4.7 · MCP clients — discovery, invocation, and multi-server routing
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - A host keeps ONE client session per server. Each session: initialize -> list_tools -> call_tool.
    (Python SDK 2.x: mcp.Client wraps transport + session in one object.)
  - With several servers, tool names can collide. The host namespaces them (Claude Code uses
    mcp__<server>__<tool>) and keeps a routing table name -> session.
  - The tool list handed to Claude is the union of every server's tools, converted to the API's
    {name, description, input_schema} shape. Discovery is cached and refreshed on list_changed.
  - Tool count matters: dozens of tools from many servers degrade selection and cost context. Load only
    the servers a task needs, or use tool search / deferred loading.

KEY IDEAS
  - The model never talks to MCP. Your loop does: Claude returns tool_use, you route it to the right
    session's call_tool, and you send the result back as a tool_result (is_error if the call failed).
  - A server that fails to start should drop out cleanly (its tools disappear), not crash the host.

RUN
  python multi_server_client.py --offline    routing demo with two in-memory fake servers
  python multi_server_client.py --discover   connect to ../server/*.py over stdio, list and route (pip install mcp)
  python multi_server_client.py              the same, plus one Claude turn (pip install mcp anthropic)
"""
import asyncio
import os
import sys
from pathlib import Path

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
SERVER_DIR = Path(__file__).resolve().parent.parent / "server"


# ---------------------------------------------------------------------------
# The routing table. Every tool is registered under a namespaced name, so two
# servers can both have "search" without clashing. The value remembers which
# session to call and the tool's original name on that server.
# ---------------------------------------------------------------------------
class Router:
    def __init__(self) -> None:
        self.routes: dict[str, tuple[str, str]] = {}
        self.sessions: dict[str, object] = {}
        self.api_tools: list[dict] = []

    def add(self, server: str, session, tools: list[dict]) -> None:
        self.sessions[server] = session
        for t in tools:
            qualified = f"mcp__{server}__{t['name']}"
            self.routes[qualified] = (server, t["name"])
            # Convert MCP's inputSchema into the Messages API's input_schema.
            self.api_tools.append({"name": qualified, "description": t["description"], "input_schema": t["inputSchema"]})

    async def call(self, qualified: str, args: dict) -> dict:
        if qualified not in self.routes:
            return {"is_error": True, "content": f"Unknown tool {qualified}."}
        server, name = self.routes[qualified]
        try:
            text, is_error = await self.sessions[server].call_tool(name, args)
            return {"is_error": is_error, "content": text}
        except Exception as e:  # a dead server becomes an error result, not a crash
            return {"is_error": True, "content": f"{server} failed: {e}"}


# ---------------------------------------------------------------------------
# Offline: two fake sessions with a colliding tool name ("search").
# ---------------------------------------------------------------------------
class FakeSession:
    def __init__(self, tools: dict):
        self.tools = tools

    async def list_tools(self) -> list[dict]:
        return [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}}}
                for n, (d, _) in self.tools.items()]

    async def call_tool(self, name: str, args: dict):
        return self.tools[name][1](args), False


async def offline_demo() -> None:
    router = Router()
    docs = FakeSession({"search": ("Search product docs.", lambda a: f"docs hit for {a['query']!r}")})
    crm = FakeSession({"search": ("Search customer records.", lambda a: f"crm hit for {a['query']!r}")})
    for name, s in (("docs", docs), ("crm", crm)):
        router.add(name, s, await s.list_tools())
    print("tools given to Claude:", [t["name"] for t in router.api_tools])
    # Pretend Claude returned these two tool_use blocks in one turn (parallel calls).
    calls = [("mcp__docs__search", {"query": "rotate key"}), ("mcp__crm__search", {"query": "jane"})]
    results = await asyncio.gather(*(router.call(n, a) for n, a in calls))
    for (n, _), r in zip(calls, results):
        print(f"{n} -> {r}")
    print(await router.call("mcp__billing__refund", {}))


# ---------------------------------------------------------------------------
# Live: real stdio connections to the two servers in ../server. In mcp 2.x the
# high-level Client takes StdioServerParameters directly: it starts the server
# process, runs initialize, and stops the process on exit (v1 code wired
# stdio_client + ClientSession by hand; both still exist). For a remote server,
# pass the transport from mcp.client.streamable_http.streamable_http_client(url).
# AsyncExitStack keeps every connection open until the end and closes them all,
# even on error.
# ---------------------------------------------------------------------------
class LiveSession:
    def __init__(self, client):
        self.c = client

    async def call_tool(self, name, args):
        res = await self.c.call_tool(name, args)
        return "\n".join(c.text for c in res.content if c.type == "text"), res.is_error


async def connect_all(stack) -> Router:
    from mcp import Client, StdioServerParameters

    router = Router()
    for name, file in (("orders", "tools_server.py"), ("docs", "resources_and_prompts.py")):
        params = StdioServerParameters(command=sys.executable, args=[str(SERVER_DIR / file)])
        try:
            client = await stack.enter_async_context(Client(params))
        except Exception as e:  # a server that won't start drops out; the host carries on
            print(f"skipping {name}: {e}", file=sys.stderr)
            continue
        listed = await client.list_tools()
        router.add(name, LiveSession(client),
                   [{"name": t.name, "description": t.description or "", "inputSchema": t.input_schema} for t in listed.tools])
    return router


async def discover_demo() -> None:
    # Real servers, real protocol, no model: shows discovery and routing only.
    from contextlib import AsyncExitStack

    async with AsyncExitStack() as stack:
        router = await connect_all(stack)
        print("tools given to Claude:", [t["name"] for t in router.api_tools])
        print(await router.call("mcp__orders__lookup_order", {"order_id": "ORD-004212"}))
        print(await router.call("mcp__orders__lookup_order", {"order_id": "ORD-000000"}))


async def live_demo() -> None:
    from contextlib import AsyncExitStack

    import anthropic

    async with AsyncExitStack() as stack:
        router = await connect_all(stack)
        client = anthropic.Anthropic()
        messages = [{"role": "user", "content": "What is the status of ORD-004211?"}]
        resp = client.messages.create(model=MODEL, max_tokens=2048, tools=router.api_tools, messages=messages)
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                r = await router.call(b.name, b.input)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": r["content"], "is_error": r["is_error"]})
        print(results)


if __name__ == "__main__":
    if "--offline" in sys.argv:
        asyncio.run(offline_demo())
    elif "--discover" in sys.argv:
        asyncio.run(discover_demo())
    else:
        asyncio.run(live_demo())
