"""2B.07 · Implementing MCP Clients and Connecting to Servers

Problem: Claude never talks to an MCP server itself. It reads Claude tool
definitions and answers with tool_use blocks, so something has to turn MCP tools
into those definitions and carry each call to the server and back. Listing the
tools on every request is wasteful, but a cached list goes stale when the
server's tools change.

Solution: The client sits between Claude and an MCP server. It connects over a
transport, lists the tools once and caches them (dropping the cache when the
server says the list changed), turns each MCP tool into a Claude tool definition,
and routes every tool_use Claude asks for to the server, sending the result back
as a tool_result.

Flow:
  Connect:   open the transport -> watch for tool-list changes
  Tools:     list once and cache -> convert to Claude tools
  Each turn: call Claude with the tools -> route each tool_use -> return the tool_results ↺

Run: pip install mcp anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: asyncio for the client and its watcher task, json for tool results,
# and Annotated for a bounded tool argument.
import asyncio
import json
from typing import Annotated

# The Anthropic SDK talks to Claude; pydantic's Field bounds the limit argument.
import anthropic
from pydantic import Field

# The MCP SDK: the client, its error and stdio settings, the server, and the Tool type.
from mcp import Client, MCPError, StdioServerParameters
from mcp.server import MCPServer
from mcp.types import Tool

# The model, and an async Claude client.
MODEL = "claude-opus-5-5"
claude = anthropic.AsyncAnthropic()  # async, so it doesn't block the MCP client

# ---- The server: in-process for the demo; normally its own process or host ----
ORDERS = {"A-1001": {"sku": "SKU-7", "qty": 2, "status": "backordered"}}  # order id -> order
STOCK = {"SKU-7": {"on_hand": 0, "restock_date": "2026-10-14"}}  # SKU -> stock level
server = MCPServer("shop", log_level="WARNING")  # keep INFO logs off the output


# Order lookup; the docstring is the description Claude will read.
@server.tool()
def get_order(order_id: str) -> str:
    """Look up an order by id, e.g. A-1001. Use it before answering about an order."""
    return json.dumps(ORDERS.get(order_id, {"error": f"no order {order_id}"}))


# Stock lookup for the SKU that get_order returns.
@server.tool()
def check_stock(sku: str) -> str:
    """Check stock for a SKU, e.g. SKU-7. Returns units on hand and restock date."""
    return json.dumps(STOCK.get(sku, {"error": f"unknown SKU {sku}"}))


# A tool whose schema has bounds (minimum, maximum), so it can't use strict mode below.
@server.tool()
def recent_orders(limit: Annotated[int, Field(ge=1, le=20)] = 5) -> str:
    """List the most recent order ids, newest first."""
    return json.dumps(list(ORDERS)[:limit])


# ---- The client ----
# A cautious list of field keywords that Claude's strict mode accepts. Any other
# keyword (minimum, maxLength, nested properties, $ref...) and strict stays off.
STRICT_OK = {"type", "title", "description", "enum", "const"}


# Converts one MCP tool listing into the dict the Messages API expects in tools=[...].
def to_claude_tool(tool: Tool) -> dict:
    """MCP tool -> Claude tool definition: same name, description and JSON Schema."""
    # Step 4: MCP and Claude both describe inputs with JSON Schema, so it carries over.
    schema = tool.input_schema
    definition = {"name": tool.name, "description": tool.description or "",
                  "input_schema": schema}
    # Turn strict on only if every field uses keywords strict mode accepts.
    if all(set(field) <= STRICT_OK for field in schema.get("properties", {}).values()):
        # STRICT needs additionalProperties: false, which MCP schemas leave out.
        definition["strict"] = True
        definition["input_schema"] = {**schema, "additionalProperties": False}
    return definition


# Wraps one MCP Client with what a host adds on top: a tool cache and call routing.
class ShopClient:
    """The host's side of one MCP connection: discovery, tool cache, routing."""

    # Sets up the connection object; nothing is opened until `async with`.
    def __init__(self, target: MCPServer | StdioServerParameters | str) -> None:
        # TRANSPORT: only the target changes; everything below stays the same.
        #   ShopClient(server)                                      in-process
        #   ShopClient(StdioServerParameters(command="python", args=["2B.03.py"]))
        #   ShopClient("https://shop.example.com/mcp")              Streamable HTTP
        self.mcp = Client(target)
        self._tools: list[dict] | None = None  # the cache: None means "list again"

    # Opening: connect to the server, then start the background watcher.
    async def __aenter__(self) -> "ShopClient":
        await self.mcp.__aenter__()  # Step 1: open the transport and do the handshake
        self._watcher = asyncio.create_task(self._watch_tools())  # Step 2
        return self

    # Closing: stop the watcher first, then close the connection.
    async def __aexit__(self, *exc: object) -> None:
        self._watcher.cancel()
        await asyncio.gather(self._watcher, return_exceptions=True)  # let it finish
        await self.mcp.__aexit__(*exc)

    # Runs in the background for as long as the connection is open.
    async def _watch_tools(self) -> None:
        # Step 2, REFRESH: the server announces tool-list changes; drop the cached list.
        async with self.mcp.listen(tools_list_changed=True) as changes:
            async for _ in changes:
                self._tools = None

    # The tools in Claude's format, from the cache when it is still valid.
    async def claude_tools(self) -> list[dict]:
        if self._tools is None:  # Step 3, CACHE: list once, not on every Claude request
            listing = await self.mcp.list_tools()  # long lists page via next_cursor
            self._tools = [to_claude_tool(t) for t in listing.tools]  # step 4 per tool
        return self._tools

    # Runs one of Claude's tool_use blocks on the server; failures become error results.
    async def call(self, block) -> dict:
        """ROUTING: send one tool_use to the server; return its tool_result."""
        # Step 6: pass Claude's tool name and input straight through to the server.
        try:
            result = await self.mcp.call_tool(block.name, block.input)
            text = "\n".join(c.text for c in result.content if c.type == "text")
            failed = result.is_error  # bad arguments, unknown tool, or the tool raised
        except MCPError as e:  # protocol failure: report it, don't drop the call
            text, failed = f"MCP error {e.code}: {e.message}", True
        print(f"  {block.name}({block.input}) -> {text}")
        # tool_use_id ties the result to Claude's call; is_error flags a failure.
        return {"type": "tool_result", "tool_use_id": block.id,
                "content": text or "(no output)", "is_error": failed}


# The agent loop: Claude asks for tools, the client routes them, results go back.
async def ask(shop: ShopClient, question: str) -> str:
    messages = [{"role": "user", "content": question}]
    while True:  # 1A.04 covers the turn limits a production loop adds
        # Step 5: call Claude with the cached, converted MCP tools.
        response = await claude.messages.create(
            model=MODEL, max_tokens=16000, tools=await shop.claude_tools(),
            system="You are the shop's support assistant. Check facts with tools.",
            # The whole conversation so far, including earlier tool results.
            messages=messages)
        messages.append({"role": "assistant", "content": response.content})  # keep the turn
        # A refusal or a cut-off reply can't continue the loop.
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        # No tool asked for: this is Claude's answer.
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        # Step 6 for every tool_use in the turn, then step 7: ↺ back to step 5.
        results = [await shop.call(b) for b in response.content if b.type == "tool_use"]
        messages.append({"role": "user", "content": results})  # all results at once


# Connect to the in-process server, show the converted tools, then ask one question.
async def main() -> None:
    async with ShopClient(server) as shop:
        for tool in await shop.claude_tools():  # recent_orders shows strict=False
            print(f"tool {tool['name']:<14} strict={tool.get('strict', False)}")
        print(await ask(shop, "When will order A-1001 arrive?"))


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
