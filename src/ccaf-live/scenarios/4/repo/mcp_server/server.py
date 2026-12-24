"""
Depot's own MCP server, code-index: one tool and one resource.

.mcp.json starts it for everyone who opens this project in Claude Code.
  - find_callers is a tool, because Claude asks it something.
  - depot://modules is a resource, because it is a list to read.

Run:
  python -m mcp_server.server   waits for an MCP client on stdin
                                needs: pip install mcp
"""

from __future__ import annotations

from mcp_server.code_index import find_callers, modules
from mcp_server.descriptions import FIND_CALLERS, INSTRUCTIONS


def build():
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    server = MCPServer("code-index", instructions=INSTRUCTIONS)

    @server.tool(name="find_callers", description=FIND_CALLERS)
    def find_callers_tool(function: str) -> list[dict]:
        try:
            return find_callers(function)
        except ValueError as exc:  # only a ToolError's words reach Claude; another error loses its text
            raise ToolError(str(exc)) from exc

    # Step 5: Offer the module list as a resource.
    #   Why: one read tells Claude what exists and how it connects.
    #   - Without it, Claude opens file after file to learn the same.
    @server.resource("depot://modules", name="modules", mime_type="application/json",
                     description="Every Depot module, what it is for and what it imports. Read it before exploring.")
    def modules_resource() -> list[dict]:
        return modules()

    return server


if __name__ == "__main__":
    build().run("stdio")
