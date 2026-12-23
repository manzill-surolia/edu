"""
S4.3 · Sharing MCP servers: .mcp.json, personal servers, secrets, resources
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Team servers go in .mcp.json, which is committed. Personal or trial
    servers go in ~/.claude.json.
  - Secrets are written as ${VAR}. Each developer's own environment
    fills them in.
  - The tools of all configured servers are found when Claude connects,
    and are available at the same time.
  - A resource is a catalogue Claude can read once, instead of finding
    things out call by call.

KEY IDEAS
  - One name, one server: local beats project, project beats user. So
    Asha can try her own code-index and her teammates keep the team's.
  - Distractor: "put the token in .mcp.json, it is only config". Wrong:
    the file is in git, so everyone who can read the repository, now or
    later, has the token.
  - Distractor: "let every developer add the team's servers to
    ~/.claude.json". Wrong: that file is personal and not in git, so the
    lists drift apart.
  - Distractor: "write your own GitHub server". Wrong: a maintained one
    exists. Build your own for what only your team has, like code-index.

RUN
  python -m mcp_server.which_servers          what Claude Code loads
  python -m mcp_server.which_servers --live   an agent uses code-index

It reads .mcp.json, and home-example/.claude.json as Asha's home folder.
Yours is never read.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from claude_env import LIVE
from mcp_server.code_index import modules
from mcp_server.descriptions import CALLERS

ROOT = Path(__file__).resolve().parents[1]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def servers_by_scope(home: dict, project_path: str) -> dict[str, dict]:
    # Step 1: The team's servers. .mcp.json is at the project's root and committed, so everyone who clones
    # the project gets them. An interactive session asks you first; `claude -p` and the Agent SDK do not ask.
    project = load(ROOT / ".mcp.json")["mcpServers"]

    # Step 2: Personal servers, in one file in the home folder that no teammate sees. At the top level they
    # load in every project ("user" scope); under a project's path, only in that project ("local" scope).
    user = home.get("mcpServers", {})
    local = home.get("projects", {}).get(project_path, {}).get("mcpServers", {})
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


def agent_options(entry: dict) -> dict:
    # Step 6: The same server in an Agent SDK agent. Its tools are called mcp__<server>__<tool>, and all
    # servers' tools sit side by side. allowed_tools approves this one by name; dontAsk refuses the rest.
    # strict_mcp_config keeps every other server on your computer out of the run.
    return {"mcp_servers": {"code-index": entry}, "strict_mcp_config": True, "permission_mode": "dontAsk",
            "tools": ["ListMcpResourcesTool", "ReadMcpResourceTool"],
            "allowed_tools": [CALLERS, "ListMcpResourcesTool", "ReadMcpResourceTool"]}


def report(person: str, scopes: dict, env: dict[str, str], say=print) -> dict:
    """Print the servers one developer ends up with, and return their entries with the variables filled in."""
    say(f"\n[3] {person} gets:")
    ready = {}
    for name, (scope, entry) in sorted(merge(scopes).items()):
        missing: set[str] = set()
        ready[name] = expand(entry, env, missing)
        target = ready[name].get("url") or " ".join([ready[name]["command"], *ready[name]["args"]])
        print(f"      {name:<11}{scope:<9}{target}")
        if missing:
            say(f"[4]     warning: {', '.join(sorted(missing))} is not set, sign-in will fail")
        elif "${" in json.dumps(entry):
            say("[4]     variables filled in")  # never print the values: one of them is a token
    return ready


def main() -> None:
    from demo.developers import ASHA_ENV, BEN_ENV, PROJECT, QUESTION
    from explain import explained

    say = explained({
        1: "This file is committed to git, so everyone who clones the project gets the same servers.",
        2: "This one is in the home folder, so no teammate gets its servers. user: in every project, local: only in this one.",
        3: "One name, one server: local beats project, project beats user. So Asha can test hers without touching the team's.",
        4: ".mcp.json holds ${GITHUB_PAT}, not the token itself. Each developer's environment fills it in, so git never sees it.",
        5: "A resource is a catalogue Claude reads once, here of all modules. Without it, Claude opens file after file.",
        6: "Only tools approved here by name may run; the rest are refused. An MCP tool's name is mcp__<server>__<tool>.",
    })

    asha = servers_by_scope(load(ROOT / "home-example" / ".claude.json"), PROJECT)
    ben = servers_by_scope({}, PROJECT)  # nothing personal set up yet
    say(f"[1] .mcp.json (team): {', '.join(asha['project'])}")
    say(f"[2] ~/.claude.json (Asha): {', '.join(asha['user'])} (user), {', '.join(asha['local'])} (local)")
    report("Asha (GITHUB_PAT is set)", asha, ASHA_ENV, say)
    team = report("Ben (new, nothing set up yet)", ben, BEN_ENV, say)

    listing = modules()
    say(f"\n[5] depot://modules: {len(listing)} modules in one read")
    for item in listing:
        if item["uses"]:
            print(f"      {item['module']:<13} uses {', '.join(item['uses'])}")
    print("    in a prompt: @code-index:depot://modules")

    # Live, the server needs the `mcp` package, so start it with the Python that runs this page.
    options = agent_options({**team["code-index"], "command": sys.executable if LIVE else "python"})
    say("\n[6] the agent may call:")
    print("\n".join(f"      {name}" for name in options["allowed_tools"]))
    if LIVE:
        from agent.sdk_agent import ask

        print(f"    answer: {ask(QUESTION, cwd=ROOT, max_turns=10, **options)}")


if __name__ == "__main__":
    main()
