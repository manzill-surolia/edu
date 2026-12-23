"""The team's MCP server: tickets from the issue tracker. Started by Claude Code from .mcp.json.

A real one would call TRACKER_URL with the token. This one answers from a small list, so it runs anywhere.
"""

import os

from mcp.server import MCPServer

TICKETS = {
    "PW-31": "nights() returns one night too many. A one-night stay is charged as two.",
    "PW-32": "moment is no longer developed. Replace it with date-fns everywhere.",
    "PW-33": "Tell people on a waiting list when a pitch becomes free.",
}
server = MCPServer("tracker")


@server.tool()
def get_ticket(ticket_id: str) -> str:
    """Get one ticket from the team's issue tracker by its id, format PW-31."""
    token = os.environ.get("TRACKER_TOKEN", "")
    if not token or token.startswith("${"):  # an unset variable arrives as the literal text ${TRACKER_TOKEN}
        raise ValueError("TRACKER_TOKEN is not set on this machine. Set it and restart Claude Code.")
    return TICKETS.get(ticket_id, f"No ticket {ticket_id}.")


if __name__ == "__main__":
    server.run()
