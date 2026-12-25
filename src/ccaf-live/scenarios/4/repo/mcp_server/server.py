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


# build(): makes the code-index MCP server, with one tool and one resource, and returns it, not yet running.
#   def build()  makes a function with this name; the last line of
#                this file calls it, when .mcp.json starts
#                python -m mcp_server.server for Claude Code
def build():
    # We import MCPServer from the mcp package here, inside the function, so the other files work without it.
    from mcp.server import MCPServer

    # We import ToolError, the one error whose words reach the model.
    from mcp.server.mcpserver.exceptions import ToolError

    # MCPServer() makes the server under the name code-index, with INSTRUCTIONS from mcp_server/descriptions.py.
    server = MCPServer("code-index", instructions=INSTRUCTIONS)

    # The decorator @server.tool offers the function below as the tool find_callers, with the clear description FIND_CALLERS.
    #   name="find_callers"       the tool's name the model sees
    #   description=FIND_CALLERS  the words the model picks it by
    #   function: str             the tool's one input: "shipping_fee"
    @server.tool(name="find_callers", description=FIND_CALLERS)
    def find_callers_tool(function: str) -> list[dict]:
        # We try find_callers(function) from mcp_server/code_index.py and return its list of calls.
        try:
            return find_callers(function)

        # Only a ToolError's words reach the model, another error loses its text, so we raise the ValueError again as a ToolError (`from exc` keeps the first error).
        except ValueError as exc:
            raise ToolError(str(exc)) from exc

    #   Good practice: offer a catalogue the model needs often as an MCP resource it reads in one go, instead of making it learn the same thing one tool call per file.

    #   Bad practice: leaving the model to learn a project's modules by opening file after file: each one costs a tool call and context before the real work starts.

    # Step 5:

    # The decorator @server.resource offers the function below as the resource depot://modules, a JSON list with a description that says to read it first.
    #   "depot://modules"             the address the model reads it at
    #   mime_type="application/json"  what kind of text it is
    #   description="..."             says to read it before exploring
    @server.resource("depot://modules", name="modules", mime_type="application/json",
                     description="Every Depot module, what it is for and what it imports. Read it before exploring.")
    def modules_resource() -> list[dict]:
        # modules(root) in mcp_server/code_index.py reads each module's docstring and imports from the syntax tree.
        return modules()

    # We return the server; run("stdio") below starts it.
    return server


if __name__ == "__main__":
    build().run("stdio")
