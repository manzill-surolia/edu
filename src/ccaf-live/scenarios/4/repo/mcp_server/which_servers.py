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


#   Good practice: put the MCP servers your whole team needs in the project's .mcp.json and commit it, so everyone's Claude Code gets the same tools.

#   Bad practice: having each developer add the team's servers by hand: setups drift, so the model has different tools, and works differently, on each machine.

# We define servers_by_scope(): it collects one developer's MCP servers, from the project and their home folder (home), and returns them by scope (-> dict).
def servers_by_scope(home: dict, project_path: str) -> dict[str, dict]:
    # Step 1:

    # load() reads the project's committed .mcp.json; its "mcpServers" are the team's servers, the "project" scope.
    project = load(ROOT / ".mcp.json")["mcpServers"]

    #   Good practice: keep personal or experimental MCP servers in your own ~/.claude.json, so you can try them without giving them to everyone who clones the project.

    #   Bad practice: adding a trial server to the committed .mcp.json: every teammate is offered it in their next session, untested.

    # Step 2:

    # The servers at the top of the home folder's ~/.claude.json load in every project: the "user" scope; get() gives {} when there are none.
    user = home.get("mcpServers", {})

    # Servers under one project's path in "projects" load only in that project: the "local" scope; each get() gives {} when a part is missing.
    local = home.get("projects", {}).get(project_path, {}).get("mcpServers", {})

    # We return the three scopes, each a dict of server names and their entries.
    return {"local": local, "project": project, "user": user}


#   Good practice: test your own version of a team MCP server by adding one with the same name at local scope; local wins, and the team's .mcp.json stays as it is.

#   Bad practice: editing the shared .mcp.json to try your version: every teammate gets your untested server too, and it is easy to forget to change it back.

# We define merge(): it puts the three scopes together, one server per name, and returns each name with its scope and entry (-> dict[str, tuple]).
def merge(scopes: dict[str, dict]) -> dict[str, tuple[str, dict]]:
    # Step 3:

    # merged starts as an empty dict.
    merged = {}

    # We add the scopes from weakest to strongest, so for one name local beats project and project beats user (`a |= b` merges b in, and b wins).
    for scope in ("user", "project", "local"):
        merged |= {name: (scope, entry) for name, entry in scopes[scope].items()}

    # We return each server name with the scope it came from and its entry.
    return merged


#   Good practice: write secrets in .mcp.json as ${VAR}, so the file can be committed and shared, and each developer's environment supplies their own key.

#   Bad practice: pasting the GitHub token into the committed .mcp.json: anyone who can read the repository can use it, and it stays in the git history.

# We define expand(): it returns a copy of a server's entry (value) with each ${VAR} filled from the developer's environment (env), and notes in missing the variables that have no value.
def expand(value, env: dict[str, str], missing: set[str]):
    # Step 4:

    # We define fill(): it gives the text that replaces one ${VAR} or ${VAR:-default} that re.sub() found (match), as text (-> str).
    def fill(match: re.Match) -> str:
        # match.group(1) is the variable's name, match.group(2) the default after ":-", or None when there is none.
        name, default = match.group(1), match.group(2)

        # If the environment has the variable, we return its value.
        if name in env:
            return env[name]

        # With no value and no default, it stays as written and is noted in missing: the server loads, but its sign-in fails.
        if default is None:
            # We add the name to missing.
            missing.add(name)

            # We return the text as written, match.group(0), the whole ${VAR}.
            return match.group(0)

        # With no value but a default, we return the default.
        return default

    # For text, re.sub() finds each ${VAR} or ${VAR:-default} with the regular expression and replaces it with what fill() returns.
    if isinstance(value, str):
        return re.sub(r"\$\{(\w+)(?::-([^}]*))?\}", fill, value)

    # For a dict, we call expand() on each value again and keep the keys (the braces are a short for loop).
    if isinstance(value, dict):
        return {k: expand(v, env, missing) for k, v in value.items()}

    # For a list, we call expand() on each item; anything else, such as a number, comes back unchanged (`if … else`).
    return [expand(v, env, missing) for v in value] if isinstance(value, list) else value


#   Good practice: connect an agent only to the MCP servers its job needs: every connected server adds tools the model may choose, and each extra one is a chance of a wrong pick.

#   Bad practice: letting the agent load every configured server: tools it doesn't need, like github's, are offered too and can be picked by mistake.

# We define agent_options(): it gives the Agent SDK options (-> dict) for an agent connected only to the code-index server (entry).
def agent_options(entry: dict) -> dict:
    # Step 6:

    # We return the options: only code-index (strict_mcp_config drops every other server), "dontAsk" refuses tools not approved, two built-in resource tools, and allowed_tools approves them and CALLERS.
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
