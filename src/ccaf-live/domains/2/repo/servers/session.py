"""
One session: connect to every listed server, put all tools side by side.

  tools()       what Claude is sent: every answering server's tools,
                as mcp__<server>__<tool>
  call_tool()   goes to the server whose tool it is
  read()        fetches a resource. The program puts the text into the
                message; it is not a tool call

Claude Code and the Agent SDK do this for you.
  - A program on the Messages API needs such a part of its own,
    at least for servers on this computer and for resources.
  - Here the servers answer inside this process, so the page runs in a
    browser; servers/try_server.py starts the real ones.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from descriptions.lookups import fail
from servers.scopes import Entry


def no_resource(uri: str) -> str:
    raise LookupError(f"no resource {uri}")


@dataclass(frozen=True)
class Server:
    """What a server has to offer. Each field stands for one request of the protocol."""
    tools: list[dict]  # tools/list
    call_tool: Callable[[str, dict], dict]  # tools/call -> {"content": [...], "isError": bool}
    resources: tuple[dict, ...] = ()  # resources/list
    read_resource: Callable[[str], str] = no_resource  # resources/read


class Session:
    def __init__(self, entries: dict[str, Entry], start: Callable[[dict], Server]):
        # Step 5: Connect to every server at the start and ask each for its tools.
        #   Why: one server that doesn't answer must not stop the others.
        #   - It is kept with its reason; the others work without it.
        #   - The server's name goes in front of each of its tools.
        self.servers: dict[str, Server] = {}
        self.failed: dict[str, str] = {}
        for name, entry in entries.items():
            try:
                self.servers[name] = start(entry.settings)
            except ConnectionError as problem:
                self.failed[name] = str(problem)
        self.owner = {f"mcp__{re.sub(r'[^A-Za-z0-9_-]', '_', name)}__{tool['name']}": (name, tool)
                      for name, server in self.servers.items() for tool in server.tools}

    def tools(self) -> list[dict]:
        return [tool | {"name": full_name} for full_name, (_, tool) in self.owner.items()]

    def call_tool(self, name: str, args: dict) -> dict:
        if name not in self.owner:
            return fail(f"no tool called {name} in this session")
        server, tool = self.owner[name]
        return self.servers[server].call_tool(tool["name"], args)

    def read(self, server: str, uri: str) -> str:
        if server not in self.servers:
            raise LookupError(f"{server} is not connected: {self.failed.get(server, 'it is on no list')}")
        return self.servers[server].read_resource(uri)
