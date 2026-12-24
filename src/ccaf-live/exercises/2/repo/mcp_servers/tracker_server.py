"""The team's MCP server: tickets from the issue tracker.

Pinewood built its own tracker, so it needed its own server.
  - For Jira or GitHub, use the server that already exists.
  - Claude Code starts this one from .mcp.json.
  - A real one would call TRACKER_URL with the token; this one answers
    from tickets.json, so it runs anywhere.
  - It needs: pip install mcp
"""

import json
import os
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

TICKETS = json.loads((Path(__file__).parent / "tickets.json").read_text(encoding="utf-8"))
server = MCPServer("tracker")


@server.tool()
def get_ticket(ticket_id: str) -> str:
    """Get one ticket from Pinewood's issue tracker by its id, for example PW-31. Returns one or two sentences: what to
    change and why. Use it first when a request names a PW number: the tickets are not in the code."""
    token = os.environ.get("TRACKER_TOKEN", "")
    if not token or token.startswith("${"):  # an unset variable arrives as the literal text ${TRACKER_TOKEN}
        # ToolError sends this text to Claude. Any other exception arrives
        # as "Error executing tool", with no reason.
        raise ToolError("TRACKER_TOKEN is not set on this machine. Set it and restart Claude Code.")
    return TICKETS.get(ticket_id, f"No ticket {ticket_id}.")


if __name__ == "__main__":
    server.run()
