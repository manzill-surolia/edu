"""
The MCP server: offers the three tools with the AFTER descriptions.

.mcp.json registers it; Claude Code or the Agent SDK starts it.
  - tools/list returns mcp_server/tool_descriptions.py word for word.
  - "alwaysLoad": true shows Claude the descriptions from the start.
  - Without it, Claude sees names and INSTRUCTIONS first,
    and gets a description when it searches for the tool.

Run:
  python -m mcp_server.server   waits for an MCP client on stdin
  (needs: pip install -r requirements.txt)
"""

from __future__ import annotations

from mcp_server.search_tools import call_tool
from mcp_server.tool_descriptions import AFTER

# For a set-up without "alwaysLoad": it says when to look for these tools.
# So it names the kinds of question they answer.
INSTRUCTIONS = ("Search the Teamcal code in codebase/teamcal: where a class, function or module is defined, who uses it, "
                "and which files hold a text. Look for these tools before you search there with grep.")


def build():
    from mcp import types
    from mcp.server.lowlevel import Server

    async def list_tools(context, params) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[
            types.Tool(name=t["name"], description=t["description"], input_schema=t["input_schema"]) for t in AFTER])

    async def run_tool(context, params) -> types.CallToolResult:
        result = call_tool(params.name, params.arguments or {})
        content = [types.TextContent(type="text", text=part["text"]) for part in result["content"]]
        return types.CallToolResult(content=content, is_error=result["isError"])

    return Server("code-search", instructions=INSTRUCTIONS, on_list_tools=list_tools, on_call_tool=run_tool)


async def serve() -> None:
    from mcp.server.stdio import stdio_server

    server = build()
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio

    asyncio.run(serve())
