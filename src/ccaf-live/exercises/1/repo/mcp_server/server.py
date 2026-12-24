"""The server: it runs a tool call and always returns a result, never a crash.

call_tool() is what the MCP server does for tools/call.
  - A failed tool comes back as an error result for Claude.

  python -m mcp_server.server --serve
      the four tools as a real MCP server (needs: pip install mcp)
"""

from __future__ import annotations

import sys

from backend import expenses
from escalation.workflow import escalate
from mcp_server.errors import explain, fail, ok
from mcp_server.tools import TOOLS

HANDLERS = {"get_expense": expenses.get_expense, "search_expenses": expenses.search_expenses,
            "approve_reimbursement": expenses.approve_reimbursement, "escalate_to_manager": escalate}
INPUTS = {t["name"]: t["inputSchema"]["required"] for t in TOOLS}


def call_tool(name: str, args: dict) -> dict:
    """What the MCP server does for tools/call. A failed tool is news for Claude, so it comes back as a result."""
    if name not in HANDLERS:
        return fail("validation", False, f"There is no tool {name}.")
    if set(args) != set(INPUTS[name]):  # strict prevents this on the Claude API, but not every MCP client has it
        return fail("validation", False, f"{name} needs exactly these inputs: {', '.join(INPUTS[name])}.")
    try:
        return ok(HANDLERS[name](**args))
    except Exception as exc:  # noqa: BLE001 - errors.py sorts it into a category
        return explain(exc)


def serve() -> None:
    """Offer the tools to any MCP client over stdio, for example Claude Code (see .mcp.json)."""
    import asyncio

    import mcp.types as types
    from mcp.server.lowlevel import Server
    from mcp.server.stdio import stdio_server

    from hooks.payment_limit import guard

    guarded = guard(call_tool)  # other clients don't have our agent's hook, so the $500 limit travels with the server

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[
            types.Tool(name=t["name"], description=t["description"], input_schema=t["inputSchema"]) for t in TOOLS])

    async def on_call(ctx, params):
        result = guarded(params.name, params.arguments or {})
        return types.CallToolResult(content=[types.TextContent(type="text", text=b["text"]) for b in result["content"]],
                                    is_error=result["isError"])

    async def main():
        server = Server("expenses", on_list_tools=list_tools, on_call_tool=on_call)
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    asyncio.run(main())


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    else:
        print("Tools:", ", ".join(HANDLERS))
        print("Start the MCP server with: python -m mcp_server.server --serve")
