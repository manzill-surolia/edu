"""
The same three tools as a real MCP server, so the subagents in .claude/agents/ can use them in Claude Code.

  python -m tools.mcp_server   what .mcp.json starts; it waits for a client. Needs: pip install mcp

Claude Code names an MCP tool mcp__<server>__<tool>: mcp__research__verify_fact, for example.
"""

from __future__ import annotations

from tools.scoped import TOOLBOX, call_tool, definitions

SERVER = "research"


def full_name(tool: str) -> str:
    return f"mcp__{SERVER}__{tool}"


def serve() -> None:
    import asyncio

    import mcp.types as types
    from mcp.server.lowlevel import Server
    from mcp.server.stdio import stdio_server

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[
            types.Tool(name=t["name"], description=t["description"], input_schema=t["input_schema"])
            for t in definitions(list(TOOLBOX))])

    async def on_call(ctx, params):
        result = call_tool(params.name, params.arguments or {}, allowed=list(TOOLBOX))
        return types.CallToolResult(content=[types.TextContent(type="text", text=result["content"])],
                                    is_error=result["is_error"])

    async def main():
        server = Server(SERVER, on_list_tools=list_tools, on_call_tool=on_call)
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    asyncio.run(main())


if __name__ == "__main__":
    serve()
