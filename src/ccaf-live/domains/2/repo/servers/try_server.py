"""
Start the real servers of Priya's list and ask what Claude Code would.

  python -m servers.try_server   needs: pip install -r requirements.txt
                                 No key: Claude has no part in it

It reads .mcp.json and home-example/.claude.json.
  - It starts the programs in them, talking over stdin and stdout.
  - GitHub's server is left out: it is online and wants your own token.
Run it after a change to servers/claims_server.py.
"""

from __future__ import annotations

import asyncio
import os
import sys

from descriptions.contracts import TOOLS
from servers.claims_server import CATALOG, read_resource
from servers.scopes import PROJECT, load, servers_for


async def visit(name: str, settings: dict) -> None:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    program = StdioServerParameters(command=settings["command"], args=settings["args"], cwd=str(PROJECT),
                                    env={**os.environ, **settings.get("env", {})})
    async with stdio_client(program) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()
        tools = (await session.list_tools()).tools
        print(f"{name}: connected\n  tools: {', '.join(tool.name for tool in tools)}")
        if name != "claims":
            return
        received = [{"name": tool.name, "description": tool.description, "input_schema": tool.input_schema} for tool in tools]
        print(f"  the texts are those of descriptions/contracts.py: {'yes' if received == TOOLS else 'NO'}")
        print(f"  resources: {', '.join(str(r.uri) for r in (await session.list_resources()).resources)}")
        catalog = (await session.read_resource(CATALOG)).contents[0].text
        same = "the same text" if catalog == read_resource(CATALOG) else "NOT the same text"
        print(f"  {CATALOG}: {len(catalog):,} characters, {same} as in the scripted run")
        for claim_id in ("TC-125", "TC-999"):
            result = await session.call_tool("verify_claim_against_policy", {"claim_id": claim_id})
            print(f"  verify_claim_against_policy({claim_id}): {'error' if result.is_error else 'worked'}\n    {result.content[0].text}")


async def main() -> None:
    home = PROJECT / "servers" / "home-example"
    env = {**os.environ, "HOME": str(home), "LARKWAY_PYTHON": sys.executable}  # the Python that has the package mcp
    for name, entry in servers_for(load(PROJECT / ".mcp.json"), load(home / ".claude.json"), env).items():
        if "command" in entry.settings:
            await visit(name, entry.settings)
        else:
            print(f"{name}: not tried here, it is at {entry.settings['url']}")


if __name__ == "__main__":
    asyncio.run(main())
