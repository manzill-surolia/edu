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

    # Step 5: Use MCP resources as a mechanism for exposing content catalogs: offer the module list as depot://modules.
    #
    #   To learn what Depot holds, Claude would open file after file, one tool call each. A catalogue of every module, what it is for and what it imports, tells it the same in one read.
    #
    #   Good practice: offer a catalogue Claude needs often as an MCP resource it reads in one go, instead of making it learn the same thing one tool call per file.
    #   Bad practice: leaving Claude to learn a project's modules by opening file after file: each one costs a tool call and context before the real work starts.
    #
    #   So the server offers that list as a resource, which Claude reads, beside the find_callers tool it calls: build().
    # server.resource("depot://modules", ...) registers the catalogue under that address, with a description that says to read it before exploring.
    @server.resource("depot://modules", name="modules", mime_type="application/json",
                     description="Every Depot module, what it is for and what it imports. Read it before exploring.")
    def modules_resource() -> list[dict]:
        # modules(root) in mcp_server/code_index.py reads each module's docstring and imports from the syntax tree.
        return modules()

    return server


if __name__ == "__main__":
    build().run("stdio")
