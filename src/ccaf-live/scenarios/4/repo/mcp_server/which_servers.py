"""
Work out which MCP servers each developer gets, as Claude Code does.

Team servers come from .mcp.json; personal ones from the home folder.
  - home-example/.claude.json stands in for Asha's home folder.
  - Yours is never read.

Run:
  python -m mcp_server.which_servers          what Claude Code loads
  python -m mcp_server.which_servers --live   an agent uses code-index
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
    # Step 1: Load project-level (.mcp.json) for shared team tooling: the servers everyone who clones the project gets.
    #
    #   The agent integrates with Model Context Protocol (MCP) servers, small programs that give Claude extra tools, and the team wants all of its developers to get the same two: code-index and github. A file committed to git at the project's root reaches everyone who clones it.
    #
    #   Good practice: put the MCP servers your whole team needs in the project's .mcp.json and commit it, so everyone's Claude Code gets the same tools.
    #   Bad practice: having each developer add the team's servers by hand: setups drift, so Claude has different tools, and works differently, on each machine.
    #
    #   So the team's servers are read from .mcp.json, which Claude Code asks you to approve once in an interactive session: servers_by_scope(home, project_path).
    # load(ROOT / ".mcp.json") reads the committed file, and its "mcpServers" key holds one entry per server name.
    project = load(ROOT / ".mcp.json")["mcpServers"]

    # Step 2: Load user-level (~/.claude.json) for personal/experimental servers, from the developer's home folder.
    #
    #   Asha uses a memory server of her own and is trying a new version of code-index. No teammate should get those, so they live in a file in her home folder that git never sees.
    #
    #   Good practice: keep personal or experimental MCP servers in your own ~/.claude.json, so you can try them without giving them to everyone who clones the project.
    #   Bad practice: adding a trial server to the committed .mcp.json: every teammate is offered it in their next session, untested.
    #
    #   So her servers are read from home, the contents of her ~/.claude.json (here home-example/.claude.json): servers_by_scope(home, project_path).
    # Servers at the top level of the file load in every project: the "user" scope.
    user = home.get("mcpServers", {})
    # Servers under one project's path load only in that project: the "local" scope.
    local = home.get("projects", {}).get(project_path, {}).get("mcpServers", {})
    return {"local": local, "project": project, "user": user}


def merge(scopes: dict[str, dict]) -> dict[str, tuple[str, dict]]:
    # Step 3: Apply MCP server scoping: keep one server per name, and local beats project, project beats user.
    #
    #   Asha's new code-index and the team's code-index have the same name, so only one can load. She wants to test hers in this project without changing the file her teammates share.
    #
    #   Good practice: test your own version of a team MCP server by adding one with the same name at local scope; local wins, and the team's .mcp.json stays as it is.
    #   Bad practice: editing the shared .mcp.json to try your version: every teammate gets your untested server too, and it is easy to forget to change it back.
    #
    #   So for each name the narrowest scope wins, and its whole entry is used, with nothing mixed in from the others: merge(scopes).
    # The scopes are laid on top of each other from widest to narrowest, so a later one replaces a server of the same name.
    merged = {}
    for scope in ("user", "project", "local"):
        merged |= {name: (scope, entry) for name, entry in scopes[scope].items()}
    return merged


def expand(value, env: dict[str, str], missing: set[str]):
    # Step 4: Use environment variable expansion in .mcp.json, for credential management without committing secrets.
    #
    #   The github server needs a token, but .mcp.json is committed, so anyone could read a token written there. The file holds ${GITHUB_PAT} instead, and each developer's own environment fills it in.
    #
    #   Good practice: write secrets in .mcp.json as ${VAR}, so the file can be committed and shared, and each developer's environment supplies their own key.
    #   Bad practice: pasting the GitHub token into the committed .mcp.json: anyone who can read the repository can use it, and it stays in the git history.
    #
    #   So every ${VAR} and ${VAR:-default} in an entry is filled in from the environment when the servers load: expand(value, env, missing).
    # fill(match) does one ${...}: the variable's value when it is set.
    def fill(match: re.Match) -> str:
        name, default = match.group(1), match.group(2)
        if name in env:
            return env[name]
        # With no value and no default, it stays as written and is noted in missing: the server loads, but its sign-in fails.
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
    # Step 6: Give the agent one server, as tools from all configured MCP servers are discovered at connection time.
    #
    #   Every server an agent connects to adds its tools, and they are all available simultaneously to the agent, named mcp__<server>__<tool>. An agent that only answers who calls what needs code-index and nothing else.
    #
    #   Good practice: connect an agent only to the MCP servers its job needs: every connected server adds tools Claude may choose, and each extra one is a chance of a wrong pick.
    #   Bad practice: letting the agent load every configured server: tools it doesn't need, like github's, are offered too and can be picked by mistake.
    #
    #   So the Agent SDK options name that one server and approve its tools by name: agent_options(entry).
    # strict_mcp_config keeps every other configured server out of the run, and "dontAsk" refuses any tool not approved here.
    return {"mcp_servers": {"code-index": entry}, "strict_mcp_config": True, "permission_mode": "dontAsk",
            # tools lists the two built-in tools that list and read MCP resources; allowed_tools approves them and CALLERS, find_callers.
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

    # Live, the server needs the `mcp` package,
    # so start it with the Python that runs this page.
    options = agent_options({**team["code-index"], "command": sys.executable if LIVE else "python"})
    say("\n[6] the agent may call:")
    print("\n".join(f"      {name}" for name in options["allowed_tools"]))
    if LIVE:
        from agent.sdk_agent import ask

        print(f"    answer: {ask(QUESTION, cwd=ROOT, max_turns=10, **options)}")


if __name__ == "__main__":
    main()
