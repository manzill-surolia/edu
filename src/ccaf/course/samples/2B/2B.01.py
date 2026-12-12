"""2B.01 · What MCP Is and Why It Exists

Problem: A shop has two unrelated backends, an orders service and a stock
service. Without a shared contract, every AI app writes its own adapter for
every backend, each with its own way to list what it can do and call it: three
apps and four backends means 3 x 4 = 12 adapters to build and maintain.

Solution: Wrap each backend in a small MCP server, so every backend ships one
server, every app ships one client, and they all speak one contract (3 + 4 = 7
pieces). One generic client function then works with both servers: it connects,
discovers the tools, reads each tool's input schema and calls it. Nothing in it
knows which server it is talking to, or which model will use the tools.

Flow:
  Servers:     wrap orders in MCP -> wrap stock in MCP
  Each server: connect -> list its tools -> fill args from schema -> call each tool ↺

Run: pip install mcp, then python 2B.01.py
"""

# Standard library: asyncio runs the async MCP client; json formats tool results.
import asyncio
import json

# The MCP SDK: Client speaks the protocol from the app's side, MCPServer from the backend's.
from mcp import Client
from mcp.server import MCPServer

# WITHOUT MCP: every AI app writes its own adapter for every backend. Three apps
# and four backends means 3 x 4 = 12 adapters, each with its own way to list
# what it can do and call it. WITH MCP: each backend ships one server, each app
# ships one client, and they all speak one contract: 3 + 4 = 7 pieces.

# The two backends' data: stand-ins for a real orders database and a warehouse system.
ORDERS = {"A-1001": {"sku": "SKU-7", "qty": 2, "status": "backordered"}}  # order id -> order
STOCK = {"SKU-7": {"on_hand": 0, "restock_date": "2026-10-14"}}  # SKU -> stock level

# Step 1 and Step 2: one MCP server per backend. The instructions tell any client what it's for.
orders_server = MCPServer("orders", instructions="Order lookups for the shop.")
stock_server = MCPServer("stock", instructions="Warehouse stock levels.")


# Step 1: the orders backend, exposed as a tool. The docstring becomes the tool's
# description and the type hint becomes its input schema.
@orders_server.tool()
def get_order(order_id: str) -> str:
    """Look up an order by id, e.g. A-1001. Returns SKU, quantity and status."""
    return json.dumps(ORDERS.get(order_id, {"error": f"no order {order_id}"}))  # error, not crash


# Step 2: the stock backend, exposed the same way on its own server.
@stock_server.tool()
def check_stock(sku: str) -> str:
    """Check stock for a SKU, e.g. SKU-7. Returns units on hand and restock date."""
    return json.dumps(STOCK.get(sku, {"error": f"unknown SKU {sku}"}))  # error, not crash


# What the user's request is about. The client picks the values a tool needs
# by reading that tool's schema, not by knowing the tool in advance.
FACTS = {"order_id": "A-1001", "sku": "SKU-7"}


# The generic client: the same code works against any MCP server it is given.
async def use_any_server(target: MCPServer) -> None:
    """The same code for every server: connect, discover, call."""
    # Step 3, CONNECT: the client and server agree on a protocol version and capabilities.
    # `target` could just as well be a stdio command or an https:// URL.
    async with Client(target) as client:
        # The server introduces itself during the handshake: name and instructions.
        name = client.server_info.name if client.server_info else "?"
        print(f"{name} (protocol {client.protocol_version}): {client.instructions}")

        # Step 4, DISCOVER: the server describes its own tools: name, description, schema.
        listing = await client.list_tools()
        for tool in listing.tools:
            print(f"  found  {tool.name}: {tool.description}")

            # Step 5, INVOKE: build arguments from the schema's required fields.
            needed = tool.input_schema.get("required", [])
            args = {field: FACTS[field] for field in needed if field in FACTS}
            # Step 6: call through the contract; the result is a list of content blocks.
            result = await client.call_tool(tool.name, args)
            text = "".join(b.text for b in result.content if b.type == "text")  # keep the text
            print(f"  call   {tool.name}({args}) -> {text}")


# Run the one generic client against both servers: ↺ back to step 3 for the next one.
async def main() -> None:
    for server in (orders_server, stock_server):
        await use_any_server(server)


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
