"""2C.05 · Tool Boundaries, Access Scoping, and Least Privilege

Problem: Every tool is a trust boundary: its inputs come from a model that may
have read hostile text. A file tool that trusts its path can be steered to
../../etc/passwd, a caller who should only read could still write, and
malformed or oversized arguments go straight into the code.

Solution: This file-backed shop server splits reading from writing, so a caller
can get one without the other, and checks every call at three gates: the input
schema, the caller's scopes, and a path check that keeps each file inside one
folder. OS permissions are the last gate, outside the code.

Flow:
  Each call: schema check -> scope check -> path stays inside root -> run the tool
  Demo:      build a server per caller -> try good and bad calls -> print ok or denied

Run: pip install mcp, then python 2C.05.py
"""

# Standard library: asyncio runs the demo, json writes a sample order, tempfile
# makes a throwaway data folder, and Path does the path checks.
import asyncio
import json
import tempfile
from pathlib import Path  # resolve() and is_relative_to() do gate 3
from typing import Annotated  # attaches Field limits to tool parameters

# The MCP SDK: client and types, the server, and ToolError for denials; pydantic's
# Field puts the limits into the input schema.
from mcp import Client, types
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError  # a denial the model can read
from pydantic import Field

# Two scopes, and which callers hold which: the bot may only read.
READ, WRITE = "files:read", "notes:write"
SCOPES = {"support-bot": {READ}, "supervisor": {READ, WRITE}}


# Path check shared by both tools: no file outside the data folder, however it is spelled.
def inside_root(root: Path, path: str) -> Path:
    """GATE 3, INPUT SANITIZATION: resolve the path, then prove it stays in root."""
    # Step 3: reject absolute paths, then check where a relative one really lands.
    if Path(path).anchor:  # "/etc/passwd", "C:\\Windows"
        raise ToolError("absolute paths are not allowed")
    target = (root / path).resolve()  # collapses "..", follows symlinks
    if not target.is_relative_to(root):  # "../../etc/passwd" ends up outside
        raise ToolError("path escapes the data folder")
    return target


# Builds one caller's server: both tools, guarded by that caller's scopes.
def build_server(root: Path, scopes: set[str]) -> MCPServer:
    """A server for one caller, holding the scopes that caller was granted."""
    # Over HTTP, one server serves every caller and the scopes come from the
    # verified access token (get_access_token().scopes, see 2C.06).
    server = MCPServer("shop-files", log_level="WARNING")

    # Step 2: the scope check every tool runs first.
    def require(scope: str) -> None:
        # GATE 2, AUTHORIZATION: the server checks the scope on every call,
        # whatever the model or the client claims.
        if scope not in scopes:
            raise ToolError(f"needs scope {scope}")

    # LEAST PRIVILEGE: reading and writing are separate tools, so a caller can get
    # one without the other, and the write tool can only append notes.
    @server.tool(annotations=types.ToolAnnotations(read_only_hint=True))
    def read_file(path: Annotated[str, Field(max_length=200)]) -> str:  # gate 1: length
        """Read a text file from the shop data folder, e.g. orders/A-1001.json."""
        require(READ)  # gate 2
        target = inside_root(root, path)  # gate 3
        if not target.is_file():
            raise ToolError(f"no file {path}")
        return target.read_text(encoding="utf-8")  # Step 4: the actual work

    # Step 1, GATE 1, SCHEMA: the pattern and length limits are in the input schema,
    # and the server rejects arguments that break them before the body runs.
    @server.tool(annotations=types.ToolAnnotations(destructive_hint=False))
    def append_note(
        order_id: Annotated[str, Field(pattern=r"^A-\d{4}$")],  # blocks "../../boot"
        text: Annotated[str, Field(min_length=1, max_length=500)],
    ) -> str:
        """Append a support note to an order, e.g. A-1001."""
        require(WRITE)  # gate 2: the support bot stops here
        target = inside_root(root, f"notes/{order_id}.txt")  # gate 3, even after gate 1
        target.parent.mkdir(exist_ok=True)
        # Step 4: append only; the tool has no way to overwrite or delete.
        with target.open("a", encoding="utf-8") as notes:
            notes.write(text + "\n")
        return f"appended to notes/{order_id}.txt"

    return server  # this caller's server, with its scopes baked in


# Turns a tool result into one short line: "ok ..." or "denied <reason>".
def outcome(result: types.CallToolResult) -> str:
    text = result.content[0].text
    if not result.is_error:  # the call got through every gate
        return "ok      " + text.strip()
    reason = text.split(": ", 1)[-1]  # drop "Error executing tool <name>: "
    lines = reason.splitlines()
    if "validation error" in lines[0]:  # gate 1: name the field and the rule
        reason = f"schema: {lines[1]} - {lines[2].split(' [')[0].strip()}"
    return "denied  " + reason


# The calls each caller tries: allowed ones and attacks that a gate should stop.
CALLS = {
    "support-bot": [
        ("read_file", {"path": "orders/A-1001.json"}),  # allowed
        ("read_file", {"path": "../../etc/passwd"}),  # gate 3: escapes the folder
        ("read_file", {"path": "/etc/passwd"}),  # gate 3: absolute path
        ("append_note", {"order_id": "A-1001", "text": "Customer called."}),  # gate 2
    ],
    "supervisor": [
        ("append_note", {"order_id": "A-1001", "text": "Customer called."}),  # allowed
        ("append_note", {"order_id": "../../boot", "text": "x"}),  # gate 1: pattern
        ("append_note", {"order_id": "A-1001", "text": "x" * 600}),  # gate 1: too long
        ("read_file", {"path": "notes/A-1001.txt"}),  # allowed: reads the new note
    ],
}


# Set up a data folder, then run each caller's calls against its own server.
async def main() -> None:
    # GATE 4, OS PERMISSIONS: in production, run the server as an OS user (or in a
    # container) that can reach only this folder. If a bug gets past gates 1-3,
    # the operating system still refuses.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()  # the only folder these tools may touch
        (root / "orders").mkdir()
        # One sample order file for read_file to find.
        order = {"sku": "SKU-7", "qty": 2, "status": "backordered"}
        (root / "orders" / "A-1001.json").write_text(json.dumps(order))
        for caller, calls in CALLS.items():
            # Step 5: a server that holds only this caller's scopes.
            async with Client(build_server(root, SCOPES[caller])) as client:
                for tool, args in calls:
                    result = await client.call_tool(tool, args)  # Step 6
                    # Show short arguments as-is and long ones by their length.
                    shown = ", ".join(f"{k}={v!r}" if len(v) < 40 else
                                      f"{k}=<{len(v)} chars>" for k, v in args.items())
                    print(f"{caller:<12} {tool}({shown})")
                    print(f"{'':<12} -> {outcome(result)}")  # Step 7


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
