"""2B.02 · Tools, Resources, and Prompts — The Three MCP Primitives

Problem: A shop server has three kinds of things to offer: a stock check, a
returns policy and a refund-reply template. They need different people in
charge. If all three were tools, the model would decide when to load the policy
and when to start a refund reply, choices that belong to the host application
and to the user.

Solution: MCP gives each controller its own primitive, and one shop server
exposes one of each. A tool is a function the model decides to call. A resource
is data at a URI that the host application decides to read into context. A
prompt is a template the user picks, often as a slash command. The client lists
all three with who controls each, then uses each once.

Flow:
  Server: tool check_stock -> resource returns policy -> prompt refund_reply
  Client: list all three -> model calls the tool -> host reads the resource -> user fills the prompt

Run: pip install mcp, then python 2B.02.py
"""

# Standard library: asyncio runs the async client; json formats the tool's result.
import asyncio
import json

# The MCP SDK: an in-process Client, and the server class with its decorators.
from mcp import Client
from mcp.server import MCPServer

# The shop's data: stock for the tool, and a Markdown policy for the resource.
STOCK = {"SKU-7": {"on_hand": 0, "restock_date": "2026-10-14"}}
RETURNS_POLICY = "# Returns\nUnused items within 30 days. Refunds go to the card."

# One server that will expose one primitive of each kind.
server = MCPServer("shop")


# Step 1, TOOL (model-controlled): Claude reads the schema and decides when to call it.
@server.tool()
def check_stock(sku: str) -> str:
    """Check stock for a SKU, e.g. SKU-7. Use it before promising a ship date."""
    return json.dumps(STOCK.get(sku, {"error": f"unknown SKU {sku}"}))


# Step 2, RESOURCE (application-controlled): data with a URI. The host decides whether
# to read it and put it in front of the model; the model doesn't call it.
@server.resource("shop://policies/returns", name="returns_policy",
                 description="The shop's returns policy.", mime_type="text/markdown")
def returns_policy() -> str:
    return RETURNS_POLICY  # read fresh each time a client asks for the URI


# Step 3, PROMPT (user-controlled): a reusable template the user picks by name,
# e.g. typing /refund_reply A-1001 in the host's chat box.
@server.prompt()
def refund_reply(order_id: str) -> str:
    """Draft a polite reply to a customer who wants a refund."""
    # The wording is fixed; only the order id the user typed changes.
    return (f"A customer wants a refund for order {order_id}. Check the order, "
            "apply the returns policy and draft a short, polite reply.")


# Prints one row of the table: primitive, who controls it, its name and description.
def row(kind: str, controller: str, name: str, description: str | None) -> None:
    print(f"{kind:<10}{controller:<15}{name:<26}{description}")


# Connect to the server, list every primitive, then use each one once.
async def main() -> None:
    async with Client(server) as client:
        # Step 4: each primitive has its own list call.
        tools = (await client.list_tools()).tools
        resources = (await client.list_resources()).resources
        prompts = (await client.list_prompts()).prompts

        # One table row per primitive, with the role that decides when it is used.
        row("PRIMITIVE", "CONTROLLED BY", "NAME", "DESCRIPTION")
        for t in tools:
            row("tool", "model", t.name, t.description)  # Claude picks it
        for r in resources:
            row("resource", "application", r.uri, r.description)  # the host loads it
        # Prompts carry named arguments, which the user fills in.
        for p in prompts:
            args = ", ".join(a.name for a in p.arguments or [])
            row("prompt", "user", f"{p.name}({args})", p.description)

        # Step 5: Claude asked for this call; here the demo stands in for the model.
        result = await client.call_tool("check_stock", {"sku": "SKU-7"})
        print("\ntool     ->", result.content[0].text)

        # Step 6: the host chose to load the policy into the conversation.
        policy = await client.read_resource("shop://policies/returns")
        content = policy.contents[0]  # a resource read returns a list of contents
        print(f"resource -> [{content.mime_type}] {content.text!r}")

        # Step 7: the user typed /refund_reply A-1001; the host fetches the filled template.
        prompt = await client.get_prompt("refund_reply", {"order_id": "A-1001"})
        for message in prompt.messages:  # ready to send to the model as the first turn
            print(f"prompt   -> {message.role}: {message.content.text}")


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
