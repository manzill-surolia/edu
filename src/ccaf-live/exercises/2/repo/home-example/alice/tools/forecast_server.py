"""Alice's experiment, not ready for the team: a weather forecast for the campsite."""

from mcp.server import MCPServer

server = MCPServer("forecast")


@server.tool()
def get_forecast(date: str) -> str:
    """Get the campsite's weather forecast for one ISO date. Sample data only."""
    return f"{date}: dry, 21 degrees (sample data)"


if __name__ == "__main__":
    server.run()
