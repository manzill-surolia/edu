"""2B.05 · Defining and Exposing Resources

Problem: A support host wants shop data in front of the model: the returns
policy, and any order the customer mentions. Orders can't each be listed in
advance, the host shouldn't wait for the model to ask for context, and a copy
the host read earlier goes stale when the warehouse ships the order.

Solution: Expose the data as resources, which a client reads by URI, each with a
MIME type. A static resource has one fixed URI; a template such as
orders://{order_id} covers a whole family. The host application, not the model,
decides what to put in the prompt. A client can subscribe to a URI, and the
server tells it when that data changes, so the host reads it again.

Flow:
  Discover: list resources -> list templates -> read each by URI
  Host:     match the question -> read the matching URIs -> wrap them in the prompt
  Update:   subscribe to A-1001 -> warehouse marks it shipped -> server notifies -> host reads again

Run: pip install mcp, then python 2B.05.py
"""

# Standard library: asyncio runs the clients, json formats orders, re matches the question.
import asyncio
import json
import re

# The MCP SDK: Client and its protocol error, the server, the request Context,
# and the error a resource raises for an unknown URI.
from mcp import Client, MCPError
from mcp.server import MCPServer
from mcp.server.mcpserver import Context  # lets a tool send notifications
from mcp.server.mcpserver.exceptions import ResourceNotFoundError

# The shop's data: orders behind the template, and the policy behind the static URI.
ORDERS = {"A-1001": {"sku": "SKU-7", "qty": 2, "status": "backordered"},
          "A-1002": {"sku": "SKU-3", "qty": 1, "status": "delivered"}}
RETURNS = "# Returns\nUnused items within 30 days of delivery. Refunds go to the card."

# One server holds both resources and the warehouse's tool.
server = MCPServer("shop-data")


# STATIC RESOURCE: one fixed URI. The scheme (shop://) is the server's choice.
@server.resource("shop://policies/returns", name="returns_policy",
                 description="Returns and refunds policy.", mime_type="text/markdown")
def returns_policy() -> str:
    return RETURNS  # the MIME type tells the host this is Markdown


# TEMPLATE: one handler serves every orders://<id>, read fresh on each request.
@server.resource("orders://{order_id}", name="order",
                 description="One order as JSON.", mime_type="application/json")
def order(order_id: str) -> str:  # {order_id} in the URI arrives as this argument
    if order_id not in ORDERS:
        raise ResourceNotFoundError(f"No order {order_id}")  # the client gets an MCPError
    return json.dumps({"order_id": order_id, **ORDERS[order_id]})


# The warehouse's tool. Changing an order is what triggers the subscription in step 9.
@server.tool()
async def mark_shipped(order_id: str, ctx: Context) -> str:
    """Mark an order as shipped. The warehouse system calls this."""
    ORDERS[order_id]["status"] = "shipped"  # Step 8: the data behind the URI changes
    # Step 9, SUBSCRIPTION: tell every client listening on this URI that it changed.
    await ctx.notify_resource_updated(f"orders://{order_id}")
    return "ok"


# Reads one resource and returns its text (a read returns a list of contents).
async def read_text(client: Client, uri: str) -> str:
    return (await client.read_resource(uri)).contents[0].text


# Steps 4-6: what a host does before calling the model; no model call happens here.
async def build_prompt(client: Client, question: str) -> str:
    """HOST-CONTROLLED: the application picks which resources go in the prompt."""
    # Step 4: plain code, not the model, matches the question to resources:
    # the policy if it mentions returns or refunds, plus one URI per order id.
    uris = ["shop://policies/returns"] if re.search(r"return|refund", question) else []
    uris += [f"orders://{order_id}" for order_id in re.findall(r"A-\d{4}", question)]
    # Steps 5-6: read each one and wrap it in a tag that names its URI.
    parts = [f'<resource uri="{uri}">\n{await read_text(client, uri)}\n</resource>'
             for uri in uris]
    return "\n".join([*parts, question])  # the context first, then the question


# Two clients on one server: the host that reads, and the warehouse that writes.
async def main() -> None:
    async with Client(server) as host, Client(server) as warehouse:
        # Step 1: the fixed-URI resources, with their MIME types.
        for r in (await host.list_resources()).resources:
            print(f"resource  {r.uri:<26}{r.mime_type:<18}{r.description}")
        # Step 2: the templates, which cover a family of URIs.
        templates = (await host.list_resource_templates()).resource_templates
        for t in templates:
            print(f"template  {t.uri_template:<26}{t.mime_type:<18}{t.description}")

        # Step 3: read a static URI and one filled-in template URI.
        for uri in ("shop://policies/returns", "orders://A-1001"):
            content = (await host.read_resource(uri)).contents[0]
            print(f"\nread {uri} [{content.mime_type}]\n{content.text}")
        try:  # a bad URI is a protocol error, not an is_error result as with tools
            await host.read_resource("orders://A-9999")
        except MCPError as e:
            print(f"\nread orders://A-9999 -> MCPError {e.code}: {e.message}")

        # Steps 4-6: the host builds the prompt it would send to Claude.
        print("\n--- prompt text the host builds (no model call here) ---")
        print(await build_prompt(host, "Can I return order A-1001 for a refund?"))

        # Step 7, SUBSCRIBE (protocol 2026-07-28): one listen stream for the URIs we
        # care about. Older servers use client.subscribe_resource(uri) instead, with
        # updates arriving through Client(..., message_handler=...).
        async with host.listen(resource_subscriptions=["orders://A-1001"]) as updates:
            await warehouse.call_tool("mark_shipped", {"order_id": "A-1001"})  # steps 8-9
            event = await asyncio.wait_for(anext(updates), timeout=5)  # wait for the notice
            # Step 10: the notification says only "this changed"; the host reads it again.
            print(f"\nupdated {event.uri} -> {await read_text(host, event.uri)}")


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
