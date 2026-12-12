"""2C.04 · Notifications, Roots, and Progress Reporting

Problem: A plain request and response leaves a lot unsaid. While a catalog
reindex runs, the user sees nothing until the final result; the server doesn't
know which folders the client lets it work in; and when the server adds a tool
at runtime, a client holding the old tool list never finds out.

Solution: Use messages that travel outside a plain request and response. While
a long tool runs, the server sends progress notifications and log messages, and
the client prints them as they arrive. The client tells the server which
folders it may work in (roots). When the server adds a tool at runtime, it
notifies the client, which lists the tools again.

Flow:
  Long tool:    ask for the roots -> check the folder -> log and report progress -> return result
  Wrong folder: folder outside the roots -> ToolError result
  List change:  add a tool at runtime -> notify the client -> client lists tools again

Run: pip install mcp, then python 2C.04.py
"""

# Standard library: asyncio runs the demo, warnings hides a deprecation notice,
# and Annotated attaches Resolve(...) to a tool parameter.
import asyncio
import warnings
from typing import Annotated

# anyio for sleeps and timeouts; the MCP client, its deprecation warning and types.
import anyio
from mcp import Client, MCPDeprecationWarning, types
from mcp.client.session import ClientRequestContext
# The server, its Context, ListRoots (a request for the client's roots) and ToolError.
from mcp.server import MCPServer
from mcp.server.mcpserver import Context, ListRoots, Resolve
from mcp.server.mcpserver.exceptions import ToolError

# Logging and roots are deprecated in the 2026-07-28 spec (SEP-2577) but still
# work. Hide the SDK's deprecation warning so the demo output stays readable.
warnings.filterwarnings("ignore", category=MCPDeprecationWarning)

# The SKUs to reindex, and the server.
CATALOG = ["SKU-1", "SKU-3", "SKU-7", "SKU-9", "SKU-12"]
server = MCPServer("shop-catalog", log_level="WARNING")


# Step 1: the request Resolve(...) sends to the client before the tool body runs.
def client_roots() -> ListRoots:
    return ListRoots()  # ROOTS: ask the client which folders it allows


# A long-running tool that checks roots, then reports logs and progress as it works.
@server.tool()
async def reindex_catalog(
    folder: str,
    roots: Annotated[types.ListRootsResult, Resolve(client_roots)],  # not in the schema
    ctx: Context,
) -> str:
    """Rebuild the search index for the catalog in a folder, given as a file:// URI."""
    # Step 2: roots tell the server where it should work. The server checks them;
    # the client and the OS still enforce real access.
    allowed = [str(root.uri).rstrip("/") for root in roots.roots]
    if not any(folder == a or folder.startswith(a + "/") for a in allowed):
        raise ToolError(f"{folder} is outside the client's roots {allowed}")  # Step 6
    # Step 3, LOG MESSAGES: one-way notifications, delivered only if the client opted in.
    await ctx.info(f"reindexing {len(CATALOG)} SKUs in {folder}")
    for done, sku in enumerate(CATALOG, start=1):
        await anyio.sleep(0.1)  # stands in for real work
        # PROGRESS: (done, total, message), sent only if the caller asked for it.
        await ctx.report_progress(done, len(CATALOG), f"indexed {sku}")
    await ctx.info("new index is live")
    return f"indexed {len(CATALOG)} SKUs"  # Step 4: the result, after all the updates


# The tool that gets added at runtime; it isn't registered until step 7.
def resize_images(sku: str, width: int = 800) -> str:
    """Resize the product images for a SKU, e.g. SKU-7."""
    return f"resized images for {sku} to {width}px"


# Changes the server's tool list while clients are connected.
@server.tool()
async def enable_image_tools(ctx: Context) -> str:
    """Turn on the image tools for this shop."""
    server.add_tool(resize_images)  # Step 7: a new tool at runtime
    # Step 8, LIST CHANGED: tell clients to fetch the tool list again. 2026-07-28
    # clients hear it on a subscriptions/listen stream; 2025 clients get the older
    # notifications/tools/list_changed message in their message_handler.
    await ctx.notify_tools_changed()
    await ctx.session.send_tool_list_changed()
    return "image tools enabled"


# ---- Client side: callbacks for what the server sends. ----
# Called for each progress notification on the call it was passed to.
async def on_progress(done: float, total: float | None, message: str | None) -> None:
    print(f"  progress {done:.0f}/{total or 0:.0f}  {message}")


# Called for each log message the server sends.
async def on_log(params: types.LoggingMessageNotificationParams) -> None:
    print(f"  log [{params.level}] {params.data}")


# Answers the server's roots request (step 1).
async def list_roots(context: ClientRequestContext) -> types.ListRootsResult:
    # The client decides which folders this server may work in.
    return types.ListRootsResult(roots=[
        types.Root(uri="file:///srv/shop/catalog", name="catalog")])


# The current tool names, as a client would see them after listing again.
async def tool_names(client: Client) -> list[str]:
    return [t.name for t in (await client.list_tools()).tools]


# Runs three scenes: progress and logs, a folder outside the roots, a tool-list change.
async def main() -> None:
    # On 2026-07-28 the client opts in to log messages with log_level; a
    # logging_callback alone receives nothing.
    async with Client(server, list_roots_callback=list_roots,
                      logging_callback=on_log, log_level="info") as client:
        # Steps 1-4: the tool asks for roots, then streams progress and logs.
        print("1. A long-running tool reports progress and logs")
        result = await client.call_tool(
            "reindex_catalog", {"folder": "file:///srv/shop/catalog"},
            progress_callback=on_progress)  # asking for progress on this call
        print("  result:", result.content[0].text)

        # Step 5: a folder outside the roots. Step 6: the tool answers with an error.
        print("2. A folder outside the client's roots")
        result = await client.call_tool("reindex_catalog", {"folder": "file:///etc"})
        print("  result:", result.content[0].text)

        # Steps 7-9: the tool list changes while connected.
        print("3. The tool list changes at runtime")
        print("  tools before:", await tool_names(client))
        # The client subscribes to change events, then waits for one.
        async with client.listen(tools_list_changed=True) as changes:
            await client.call_tool("enable_image_tools", {})  # steps 7-8 on the server
            with anyio.fail_after(2):  # don't wait forever for the notification
                async for event in changes:
                    print(f"  notification: {type(event).__name__}")
                    break  # one notification is enough
        print("  tools after: ", await tool_names(client))  # Step 9: list again


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
