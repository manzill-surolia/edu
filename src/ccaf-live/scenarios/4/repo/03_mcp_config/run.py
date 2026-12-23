"""
S4.3 · Sharing MCP servers: .mcp.json, personal servers, secrets, resources
Scenario 4 · Developer Productivity with Claude

WHAT THE EXAM TESTS
  - Team servers go in .mcp.json, which is committed. Personal or trial servers go in ~/.claude.json.
  - Secrets are written as ${VAR}. Each developer's own environment fills them in.
  - The tools of every connected server are available at the same time.
  - A resource is a catalogue Claude can read once, instead of finding things out call by call.
  - Use a maintained server for a standard system such as GitHub. Build your own for what only your team has.

EXAM TRAP
  Putting the token itself in .mcp.json because the file "is only config". It is in git, so everyone who can
  read the repository, now or later, has the token.

THE FILES
  .mcp.json                   the team's two servers (this folder plays the project's root)
  home-example/.claude.json   what Asha has in her home folder. Yours is never read here.

RUN
  python 03_mcp_config/run.py          shows what Claude Code would load, no key needed
  python 03_mcp_config/run.py --live   an Agent SDK agent uses the code-index server
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from claude_env import LIVE, MODEL, require_key  # noqa: E402
from code_index import modules  # noqa: E402

PROJECT = "/home/asha/depot"  # where Asha keeps the project; ~/.claude.json lists local servers by this path


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def servers_by_scope(home: dict) -> dict[str, dict]:
    # Step 1: The team's servers. .mcp.json is at the project's root and committed, so everyone who clones
    # the project gets them. An interactive session asks you first; `claude -p` and the Agent SDK do not ask.
    project = load(HERE / ".mcp.json")["mcpServers"]
    print("[1] .mcp.json (team): " + ", ".join(project))

    # Step 2: Personal servers, in one file in the home folder that no teammate sees. At the top level they
    # load in every project ("user" scope); under a project's path, only in that project ("local" scope).
    user = home.get("mcpServers", {})
    local = home.get("projects", {}).get(PROJECT, {}).get("mcpServers", {})
    print(f"[2] ~/.claude.json (Asha): {', '.join(user)} (user), {', '.join(local)} (local)")
    return {"local": local, "project": project, "user": user}


def merge(scopes: dict[str, dict]) -> dict[str, tuple[str, dict]]:
    # Step 3: One name, one server: local beats project, project beats user. The winner's whole entry is
    # used, nothing is mixed in from the others. So Asha can try a new code-index without touching the team's.
    merged = {}
    for scope in ("user", "project", "local"):
        merged |= {name: (scope, entry) for name, entry in scopes[scope].items()}
    return merged


def expand(value, env: dict[str, str], missing: set[str]):
    # Step 4: Fill in ${VAR} and ${VAR:-default} from the developer's environment. A missing variable with
    # no default is left as written, with a warning. Claude Code does the same, so the server still loads,
    # but signing in to it fails.
    def fill(match: re.Match) -> str:
        name, default = match.group(1), match.group(2)
        if name in env:
            return env[name]
        if default is None:
            missing.add(name)
            return match.group(0)
        return default

    if isinstance(value, str):
        return re.sub(r"\$\{(\w+)(?::-([^}]*))?\}", fill, value)
    if isinstance(value, dict):
        return {k: expand(v, env, missing) for k, v in value.items()}
    return [expand(v, env, missing) for v in value] if isinstance(value, list) else value


def report(person: str, scopes: dict, env: dict[str, str]) -> dict:
    """Print the servers one developer ends up with."""
    print(f"\n[3] {person} gets:")
    ready = {}
    for name, (scope, entry) in sorted(merge(scopes).items()):
        missing: set[str] = set()
        ready[name] = expand(entry, env, missing)
        target = ready[name].get("url") or " ".join([ready[name]["command"], *ready[name]["args"]])
        print(f"      {name:<11}{scope:<9}{target}")
        if missing:
            print(f"[4]     warning: {', '.join(sorted(missing))} is not set, sign-in will fail")
        elif "${" in json.dumps(entry):
            print("[4]     variables filled in")  # never print the values: one of them is a token
    return ready


def show_catalogue() -> None:
    # Step 5: code-index offers its module list as a resource, depot://modules. One read tells Claude what
    # exists and how it connects. Without it, Claude has to open file after file to learn the same.
    listing = modules()
    print(f"\n[5] depot://modules: {len(listing)} modules in one read")
    for item in listing:
        if item["uses"]:
            print(f"      {item['module']:<13} uses {', '.join(item['uses'])}")
    print("    in a prompt: @code-index:depot://modules")


def agent_options(entry: dict) -> dict:
    # Step 6: The same server in an Agent SDK agent. Its tools are called mcp__<server>__<tool>, and all
    # servers' tools sit side by side. allowed_tools approves this one by name; dontAsk refuses the rest.
    # setting_sources=[] and strict_mcp_config keep your own servers and settings out of the run.
    return {"mcp_servers": {"code-index": entry}, "strict_mcp_config": True, "setting_sources": [],
            "tools": ["ListMcpResourcesTool", "ReadMcpResourceTool"], "permission_mode": "dontAsk",
            "allowed_tools": ["mcp__code-index__find_callers", "ListMcpResourcesTool", "ReadMcpResourceTool"]}


async def ask_live(options: dict) -> None:
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, ToolUseBlock, query

    prompt = "Read the module catalogue, then tell me in two sentences which modules break if shipping_fee changes."
    async for message in query(prompt=prompt, options=ClaudeAgentOptions(cwd=HERE, model=MODEL, max_turns=10, **options)):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    print(f"    {block.name}({json.dumps(block.input)})")
        elif isinstance(message, ResultMessage):
            print(f"    {message.subtype}: {message.result}")


if __name__ == "__main__":
    asha = servers_by_scope(load(HERE / "home-example" / ".claude.json"))
    report("Asha (GITHUB_PAT is set)", asha, {"GITHUB_PAT": "sample-value"})
    team = report("Ben (new, nothing set up yet)", {**asha, "user": {}, "local": {}}, {})
    show_catalogue()

    # Live, the server needs the `mcp` package, so start it with the Python that runs this page.
    options = agent_options({**team["code-index"], "command": sys.executable if LIVE else "python"})
    print("\n[6] the agent may call:")
    print("\n".join(f"      {name}" for name in options["allowed_tools"]))
    if LIVE:
        import asyncio

        require_key()
        asyncio.run(ask_live(options))
