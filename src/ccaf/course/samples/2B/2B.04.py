"""2B.04 · Defining and Exposing Tools via MCP

Problem: Claude decides how to call a tool from its schema and description
alone. If the schema says only "a string" or "an integer", Claude can send an
order id in the wrong format or a quantity of 50, results come back as loose
text, the host can't tell a harmless lookup from a cancel that destroys data,
and an unexpected exception reaches the model only as "Error executing tool".

Solution: Tools are decorated functions, and the SDK builds each input schema
from the type hints: Annotated + Field add descriptions and bounds, Literal
becomes an enum. A pydantic return type becomes an output schema plus
structured content. ToolAnnotations tell the host which tools only read and
which destroy data, and ToolError returns an expected failure to the model as
an is_error result it can act on.

Flow:
  Define: type hints + Field -> decorator builds the schemas -> annotations mark the risk
  Demo:   list schemas and hints -> call with good and bad args -> structured result or is_error

Run: pip install mcp, then python 2B.04.py (runs the demo client). With --stdio it
serves over stdio: npx @modelcontextprotocol/inspector python 2B.04.py --stdio
"""

# Standard library: asyncio runs the demo, json prints schemas, sys reads the flag,
# and Annotated / Literal carry the extra schema information.
import asyncio
import json
import sys
from typing import Annotated, Literal  # hints that add schema details

# pydantic: BaseModel for the structured return type, Field for descriptions and bounds.
from pydantic import BaseModel, Field

# The MCP SDK: the test client, the server, the expected-error type and the tool hints.
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations  # read-only / destructive hints for the host

# Step 1: a Literal becomes an enum in the schema, so only these four values are valid.
Status = Literal["placed", "backordered", "shipped", "cancelled"]


class Order(BaseModel):  # STRUCTURED RETURN: becomes the tool's output schema
    order_id: str
    sku: str
    qty: int
    status: Status  # the enum above


# The shop's orders, stored as Order objects so tools can return them directly.
ORDERS = {  # order id -> Order
    "A-1001": Order(order_id="A-1001", sku="SKU-7", qty=2, status="backordered"),
    "A-1002": Order(order_id="A-1002", sku="SKU-3", qty=1, status="shipped"),
}

# PARAMETER DOCS: the description and pattern go into the JSON Schema Claude sees.
OrderId = Annotated[str, Field(description="Order id, e.g. A-1001.",
                               pattern=r"^A-\d{4}$")]

# One server for all three tools.
server = MCPServer("shop-tools")


# Shared lookup for every tool: returns the order, or fails in a way the model can read.
def find(order_id: str) -> Order:
    if order_id not in ORDERS:
        # ToolError = an error you expected: the message reaches the model as an
        # is_error result. Any other exception counts as a crash: the client sees
        # only "Error executing tool <name>" and the server logs the traceback.
        raise ToolError(f"No order {order_id}. Ask the customer to check the id.")
    return ORDERS[order_id]


# Step 2: the decorator turns the hints into the input schema (OrderId) and the output
# schema (Order). Step 3: read_only_hint tells the host this tool changes nothing.
@server.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_order(order_id: OrderId) -> Order:
    """Look up one order. Use it before answering any question about an order."""
    return find(order_id)


# A tool that writes, but doesn't destroy anything: the quantity can be changed back.
@server.tool(annotations=ToolAnnotations(read_only_hint=False,  # it writes...
                                         destructive_hint=False))  # ...but can be undone
def set_quantity(order_id: OrderId,
                 qty: Annotated[int, Field(ge=1, le=10, description="New quantity.")]
                 ) -> Order:  # ge / le become minimum / maximum in the schema
    """Change the quantity on an order that hasn't shipped. Max 10 units."""
    order = find(order_id)
    # A business rule the schema can't express, so the body checks it.
    if order.status == "shipped":
        raise ToolError(f"{order_id} has shipped; its quantity can't change.")
    order.qty = qty
    return order  # the updated order, as structured content


# A destructive tool: the hints warn the host, which can ask the user to confirm.
# Idempotent: cancelling the same order twice has the same effect as once.
@server.tool(annotations=ToolAnnotations(destructive_hint=True, idempotent_hint=True))
def cancel_order(order_id: OrderId,
                 reason: Literal["customer_request", "out_of_stock", "fraud"]) -> str:
    """Cancel an order that hasn't shipped. This can't be undone; confirm first."""
    order = find(order_id)
    # Shipped orders go through returns instead; say so, so the model can tell the user.
    if order.status == "shipped":
        raise ToolError(f"{order_id} has shipped; start a return instead.")
    order.status = "cancelled"  # the destructive part: no way back
    return f"Cancelled {order_id} ({reason})."


# The demo client: show what the host sees, then try good and bad calls.
async def demo() -> None:
    async with Client(server) as client:
        # Step 4: every tool's hints and schemas, as the host and Claude receive them.
        for tool in (await client.list_tools()).tools:
            hints = tool.annotations or ToolAnnotations()  # no annotations = defaults
            print(f"{tool.name}: read_only={hints.read_only_hint} "
                  f"destructive={hints.destructive_hint}")
            print("  input: ", json.dumps(tool.input_schema))  # from the type hints
            print("  output:", json.dumps(tool.output_schema))  # from the return type

        # Step 5: one good call and four that break a schema rule or a business rule.
        calls = [
            ("get_order", {"order_id": "A-1001"}),  # structured result
            ("get_order", {"order_id": "1001"}),  # fails the schema's pattern
            ("set_quantity", {"order_id": "A-1001", "qty": 50}),  # over the bound
            ("cancel_order", {"order_id": "A-1002", "reason": "customer_request"}),  # shipped
            ("cancel_order", {"order_id": "A-1001", "reason": "out_of_stock"}),  # succeeds
        ]
        print()
        for name, args in calls:  # the server validates each call's arguments first
            result = await client.call_tool(name, args)
            # Step 6. Success: structured_content (and the same JSON as text in content).
            # Failure: no exception on the client; is_error=True and a message.
            body = (result.content[0].text if result.is_error
                    else result.structured_content)
            print(f"{name}({args})\n  is_error={result.is_error} -> {body}")


# Run the demo, or serve over stdio for the MCP Inspector or a host.
if __name__ == "__main__":
    if "--stdio" in sys.argv:
        server.run(transport="stdio")  # what the Inspector or a host launches
    else:
        asyncio.run(demo())
