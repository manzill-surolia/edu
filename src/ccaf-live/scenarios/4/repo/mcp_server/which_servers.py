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

# One server's entry in a config file: {"command": "npx", "args": [...]}.
ServerEntry = dict

# Where a server came from, and its entry: ("local", {...}).
ScopedServer = tuple[str, ServerEntry]

# Each server's name with its scope and entry: {"memory": ("user", {...})}.
MergedServers = dict[str, ScopedServer]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


#   Good practice: put the MCP servers your whole team needs in the project's .mcp.json and commit it, so everyone's Claude Code gets the same tools.

#   Bad practice: having each developer add the team's servers by hand: setups drift, so the model has different tools, and works differently, on each machine.

# servers_by_scope(): collects one developer's MCP servers, from the project and their home folder, by scope.
#   def servers_by_scope(...)  makes a function with this name; main()
#                              below and tests/test_which_servers.py call it
#   home: dict                 input: the home folder's ~/.claude.json:
#                              {"mcpServers": {...}, "projects": {...}}
#   project_path: str          input: its folder, "/home/asha/depot"
#   -> dict[str, dict]         returns {"local": {...}, "project": {...},
#                              "user": {...}}, each server name -> its entry
def servers_by_scope(home: dict, project_path: str) -> dict[str, dict]:
    # Step 1:

    # load() reads the project's committed .mcp.json; its "mcpServers" are the team's servers, the "project" scope.
    project = load(ROOT / ".mcp.json")["mcpServers"]

    #   Good practice: keep personal or experimental MCP servers in your own ~/.claude.json, so you can try them without giving them to everyone who clones the project.

    #   Bad practice: adding a trial server to the committed .mcp.json: every teammate is offered it in their next session, untested.

    # Step 2:

    # The servers at the top of the home folder's ~/.claude.json load in every project: the "user" scope; get() gives {} when there are none.
    user = home.get("mcpServers", {})

    # projects holds the home folder's settings per project path; get() gives {} when there is no "projects".
    projects = home.get("projects", {})

    # this_project is the part under this project's path, "/home/asha/depot"; get() gives {} when there is none.
    this_project = projects.get(project_path, {})

    # We take its "mcpServers", which load only in that project: the "local" scope; get() gives {} when there are none.
    local = this_project.get("mcpServers", {})

    # We return the three scopes, each a dict of server names and their entries.
    return {"local": local, "project": project, "user": user}


#   Good practice: test your own version of a team MCP server by adding one with the same name at local scope; local wins, and the team's .mcp.json stays as it is.

#   Bad practice: editing the shared .mcp.json to try your version: every teammate gets your untested server too, and it is easy to forget to change it back.

# merge(): puts the three scopes together, one server per name.
#   def merge(...)           makes a function with this name; report()
#                            below and tests/test_which_servers.py call it
#   scopes: dict[str, dict]  input: what servers_by_scope() returns
#   -> MergedServers         returns each name with its scope and entry:
#                            {"code-index": ("local", {...}), ...}
def merge(scopes: dict[str, dict]) -> MergedServers:
    # Step 3:

    # merged starts as an empty dict.
    merged = {}

    # We add the scopes from weakest to strongest, so for one name local beats project and project beats user (`a |= b` merges b in, and b wins).
    for scope in ("user", "project", "local"):
        # We merge in this scope's servers, each name with its scope and entry; a name already in merged gets the stronger one (the braces are a short for loop).
        #   scopes[scope].items()         each server's name and entry
        #   name: (scope, entry)          name -> ("user", {...})
        #   {... for name, entry in ...}  a dict of them (a short for loop)
        merged |= {name: (scope, entry) for name, entry in scopes[scope].items()}

    # We return each server name with the scope it came from and its entry.
    return merged


#   Good practice: write secrets in .mcp.json as ${VAR}, so the file can be committed and shared, and each developer's environment supplies their own key.

#   Bad practice: pasting the GitHub token into the committed .mcp.json: anyone who can read the repository can use it, and it stays in the git history.

# expand(): returns a copy of a server's entry with each ${VAR} filled from the developer's environment, and notes the variables with no value.
#   def expand(...)      makes a function with this name; report() below
#                        calls it, and it calls itself for what is inside
#   value                input: an entry, or a part of one: "Bearer
#                        ${GITHUB_PAT}"
#   env: dict[str, str]  input: the environment, {"GITHUB_PAT": "..."}
#   missing: set[str]    input: the set it adds each name with no value to
def expand(value, env: dict[str, str], missing: set[str]):
    # Step 4:

    # fill(): gives the text that replaces one ${VAR} or ${VAR:-default} that re.sub() found.
    #   def fill(...)    makes a function inside expand(); re.sub() below
    #                    calls it once for each ${...} it finds
    #   match: re.Match  input: what was found, "${GITHUB_PAT}"
    #   -> str           returns the text to put in its place
    def fill(match: re.Match) -> str:
        # match.group(1) is the variable's name: "GITHUB_PAT".
        name = match.group(1)

        # match.group(2) is the default after ":-", or None when there is none.
        default = match.group(2)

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

    # If value is text (str), we fill in its variables.
    if isinstance(value, str):
        # re.sub() finds each ${VAR} or ${VAR:-default} with the regular expression, and we return the text with each one replaced by what fill() returns.
        #   \$\{(\w+)       "${" and the name, group 1: "GITHUB_PAT"
        #   (?::-([^}]*))?  an optional ":-" and default, group 2
        #   \}              the closing "}"
        return re.sub(r"\$\{(\w+)(?::-([^}]*))?\}", fill, value)

    # For a dict, we call expand() on each value again and keep the keys (the braces are a short for loop).
    if isinstance(value, dict):
        return {k: expand(v, env, missing) for k, v in value.items()}

    # For a list, we call expand() on each item and return the new list (the brackets are a short for loop).
    if isinstance(value, list):
        return [expand(v, env, missing) for v in value]

    # Anything else, such as a number, comes back unchanged.
    return value


#   Good practice: connect an agent only to the MCP servers its job needs: every connected server adds tools the model may choose, and each extra one is a chance of a wrong pick.

#   Bad practice: letting the agent load every configured server: tools it doesn't need, like github's, are offered too and can be picked by mistake.

# agent_options(): gives the Agent SDK options for an agent connected only to the code-index server.
#   def agent_options(...)  makes a function with this name; main() below
#                           and tests/test_which_servers.py call it
#   entry: dict             input: code-index's entry, {"command":
#                           "python", "args": ["-m", "mcp_server.server"],
#                           ...}
#   -> dict                 returns the options, for ask() with --live
def agent_options(entry: dict) -> dict:
    # Step 6:

    # We return the options: only code-index (strict_mcp_config drops every other server), two built-in resource tools, and only tools approved by name may run.
    #   "mcp_servers": {...}          the one server the agent connects to
    #   "strict_mcp_config": True     ignore every other configured server
    #   "permission_mode": "dontAsk"  refuse a tool that is not approved
    #   "tools": [...]                the built-in tools it may have
    #   "allowed_tools": [...]        approved by name, CALLERS too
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
