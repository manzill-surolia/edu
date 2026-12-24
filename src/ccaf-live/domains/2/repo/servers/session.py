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
        # Step 5: Connect to every configured server: their tools are discovered at connection time, all on one list.
        #
        #   A session starts every server on its list and asks each for its tools, so the tools of all configured servers are available simultaneously to the agent: Priya's session has 9 tools of 3 servers. One server that doesn't answer, such as github without a token, must not take the others down with it.
        #
        #   Good practice: Run /mcp in Claude Code at the start of a session to see which servers connected and which failed, because a failed server's tools are simply missing.
        #   Bad practice: Assuming every configured server is working: when one fails, say for a missing token, Claude carries on without its tools and may answer without that data.
        #
        #   So a server that fails is kept with its reason, the others work without it, and each tool gets its server's name in front, as in mcp__claims__extract_coverage_terms: Session(entries, start) does it.
        # servers: the ones that answered; failed: each one that didn't, with its reason.
        self.servers: dict[str, Server] = {}
        self.failed: dict[str, str] = {}
        # start(entry.settings) starts one server and returns what it offers; a ConnectionError leaves the others running.
        for name, entry in entries.items():
            try:
                self.servers[name] = start(entry.settings)
            except ConnectionError as problem:
                self.failed[name] = str(problem)
        # The full name mcp__<server>__<tool> keeps apart two servers' tools of the same name, and says whose each one is.
        self.owner = {}
        for name, server in self.servers.items():
            # re.sub() turns any character a tool name can't hold into "_".
            safe = re.sub(r"[^A-Za-z0-9_-]", "_", name)
            for tool in server.tools:
                self.owner[f"mcp__{safe}__{tool['name']}"] = (name, tool)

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
