"""A shared MCP server and a personal one, side by side.

It works out which servers each person's session gets, and from where.
  - The team's .mcp.json names variables, never a token.
  - A server in ~/.claude.json reaches only its owner.

Run:
  python -m checks.server_scopes          works out who gets which
                                          server, no key
  python -m checks.server_scopes --live   real Claude Code starts both
                                          servers and calls a tool on
                                          each
"""

from __future__ import annotations

import json
import re
import textwrap

from checks.team import HOMES, PROJECT, check

REFERENCE = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")
SECRET_NAME = re.compile(r"TOKEN|KEY|SECRET|PASSWORD|AUTHORIZATION", re.I)

# The variables that nobody set, by name: ["TRACKER_TOKEN"].
MissingVariables = list[str]

# One person's servers, {name: (scope, settings)}, then MissingVariables.
SessionServers = tuple[dict, MissingVariables]


def load(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


#   Good practice: write credentials in .mcp.json as ${VAR}, so the file can be committed and shared while each person's key stays in their own environment.

#   Bad practice: pasting a real token into .mcp.json: anyone who can read the repository has it, and it stays in the git history even after you remove it.

# literal_secrets(): lists the settings whose name looks like a
# credential (SECRET_NAME) and that hold plain text, also as the default
# in ${VAR:-default}.
#   def literal_secrets(...)  makes a function with this name; main() and
#                             tests/test_server_scopes.py call it
#   servers: dict             input: the servers of a file by name,
#                             {"tracker": {"env": {...}}}
#   -> list[str]              returns "server.SETTING" for each one found:
#                             ["tracker.TRACKER_TOKEN"]
def literal_secrets(servers: dict) -> list[str]:
    # Step 1:

    # We start an empty list, flagged, for the settings we find.
    flagged = []

    # We read each server's env and headers settings, since a token can be passed either way.
    for name, server in servers.items():
        # get() gives the server's env settings, or {} when it has none.
        env_settings = server.get("env", {})

        # get() gives its headers settings, or {} when it has none.
        header_settings = server.get("headers", {})

        # We put both into one dict, so each setting is checked the same way.
        #   **env_settings     lays the env dict out, key by key
        #   **header_settings  then the headers, key by key
        settings = {**env_settings, **header_settings}

        # We go through each setting's name (key) and value.
        for key, value in settings.items():
            # If the name does not look like a credential (SECRET_NAME), the setting can't hold a secret, and we go on to the next one.
            if not SECRET_NAME.search(key):
                continue

            # If REFERENCE finds no ${VAR} in the value, the value itself is plain text: the mistake is a pasted token, so we flag it.
            if not REFERENCE.search(value):
                # We append the setting as "server.SETTING": "tracker.TRACKER_TOKEN".
                flagged.append(f"{name}.{key}")

                # continue goes on to the next setting.
                continue

            # We go through each ${VAR} in the value; reference[2] is its default after ":-", or None when it has none.
            for reference in REFERENCE.finditer(value):
                # A default is plain text too, committed like a pasted token, so we flag the setting.
                if reference[2]:
                    # We append the setting as "server.SETTING".
                    flagged.append(f"{name}.{key}")

                    # One default is enough: break stops looking at this value.
                    break

    # We return the settings we flagged.
    return flagged


# expand(): fills in ${VAR} and ${VAR:-default} in a server's settings,
# at any depth, from the person's env.
#   def expand(...)     makes a function with this name; servers_for()
#                       calls it, and it calls itself for a dict or list
#   value               input: a setting, a dict or a list of them,
#                       "${TRACKER_URL:-https://tracker.example.com}"
#   env: dict           input: the person's environment variables,
#                       {"TRACKER_TOKEN": "..."}
#   missing: list[str]  input: where a name with no value and no default
#                       goes: ["TRACKER_TOKEN"]
#   returns             the value with each ${...} filled in
def expand(value, env: dict, missing: list[str]):
    # If value is a dict, we call expand() again on each of its values and keep the keys (the braces are a short for loop).
    if isinstance(value, dict):
        return {k: expand(v, env, missing) for k, v in value.items()}

    # If value is a list, we call expand() again on each of its items (the brackets are a short for loop).
    if isinstance(value, list):
        return [expand(v, env, missing) for v in value]

    #   Good practice: set every ${VAR} the file needs before you start; when Claude Code warns one is unset, fix it then, or the server gets the literal ${VAR} and fails later.

    #   Bad practice: putting a real key in as the default (${TOKEN:-abc123}): it is committed like a pasted token, and every teammate quietly uses yours.

    # fill(): gives the text that takes the place of one ${...}.
    #   def fill(...)  makes a function with this name; REFERENCE.sub()
    #                  below calls it for each ${...} it finds
    #   m: re.Match    input: the ${...} REFERENCE found, "${TRACKER_TOKEN}"
    #   -> str         returns the text for its place: the person's value,
    #                  the default, or ${NAME} as it was
    def fill(m: re.Match) -> str:
        # Step 2:

        # m.groups() gives the variable's name, and its default after ":-", or None when it has none.
        #   m.groups()     the two parts: ("TRACKER_URL",
        #                  "https://tracker.example.com")
        #   name, default  fills two names, one from each part
        name, default = m.groups()

        # The person's own environment comes first: if it has the name, its value is used as it is, like Alice's TRACKER_TOKEN.
        if name in env:
            return env[name]

        # If the name has no value and no default (default is None), we report it and leave it as written.
        if default is None:
            # We append the name to the missing list, so it can be reported by name.
            missing.append(name)

            # We return the whole match, m.group(0), so ${NAME} stays as it was, as Claude Code leaves it.
            return m.group(0)

        # Otherwise the default fills in, as it does for TRACKER_URL.
        return default

    # REFERENCE.sub() calls fill() for every ${...} in the text (value) and puts its answer in that place.
    return REFERENCE.sub(fill, value)


#   Good practice: try a new MCP server in your own user or local scope first (claude mcp add --scope user), so teammates' sessions stay unchanged until it is proven.

#   Bad practice: adding an untested server to the shared .mcp.json: every teammate who pulls is asked to approve it, then gets its tools, bugs and all.

# servers_for(): every server one person's session gets, with its scope,
# and the variables nobody set.
#   def servers_for(...)  makes a function with this name; main() and
#                         tests/test_server_scopes.py call it
#   env: dict             input: the person's environment variables,
#                         {"TRACKER_TOKEN": "..."}
#   project_file: dict    input: the team's .mcp.json, read as a dict
#   personal_file: dict   input: the person's ~/.claude.json, as a dict
#   -> SessionServers     returns {name: (scope, settings)} and the names
#                         nobody set: ({"tracker": ("project", {...})}, [])
def servers_for(env: dict, project_file: dict, personal_file: dict) -> SessionServers:
    # Step 3:

    # The person's entries for each project in ~/.claude.json, under "projects"; get() gives {} when there are none.
    projects = personal_file.get("projects", {})

    # This project's entry, found by its path as text, str(PROJECT); {} when it is missing.
    this_project = projects.get(str(PROJECT), {})

    # The local scope is that entry's "mcpServers"; {} when it has none.
    local = this_project.get("mcpServers", {})

    # We list the three scopes in order, user, project, local; the order matters for the merge below: a later scope wins a name it shares with an earlier one.
    #   ("user", ...)     ~/.claude.json's own mcpServers, {} when none
    #   ("project", ...)  the team's .mcp.json servers
    #   ("local", local)  this person's servers for this project only
    scopes = [("user", personal_file.get("mcpServers", {})), ("project", project_file["mcpServers"]), ("local", local)]

    #   Good practice: to change a team MCP server for yourself, copy its whole entry into your local scope under the same name, because Claude Code uses one entry whole, never a mix.

    #   Bad practice: a local entry with the team server's name and only the one setting you changed: it replaces the team's whole entry, so the settings you left out are gone.

    # Step 4:

    # merged starts empty; it will hold every server of every scope, by name.
    merged = {}

    # We go through the scopes in order, each with its servers.
    for scope, servers in scopes:
        # We go through the servers of this scope, each with its settings.
        for name, server in servers.items():
            # We store the server under its name with its scope; a name seen again replaces the earlier entry whole, so the later scope wins.
            merged[name] = (scope, server)

    # missing starts empty and collects every variable nobody set, so it can be reported by name.
    missing: list[str] = []

    # kept starts empty; it will hold each server with its settings filled in.
    kept = {}

    # We go through the merged servers, each with its scope and settings.
    #   name, (scope, server)  fills three names from each item:
    #                          "tracker", ("project", {...})
    for name, (scope, server) in merged.items():
        # expand(server, env, missing) fills in the server's ${VAR} settings for this person.
        filled = expand(server, env, missing)

        # We keep the server under its name, with its scope and the filled settings.
        kept[name] = (scope, filled)

    # We return the kept servers and the missing list.
    return kept, missing


def main() -> None:
    from demo.environments import ENVIRONMENT
    from explain import explained

    say = explained({
        1: "The team's .mcp.json is in git, so it names the token's variable, not the token. The address may have a default.",
        2: "Your environment fills in the values. With no value and no default, Claude Code warns and the server fails later.",
        3: "Servers in your own home folder reach nobody else, so you can try one out without changing the team's setup.",
        4: "All servers are added together. Only when two share a name does one win, and then its whole entry is used.",
    })
    shared = load(PROJECT / ".mcp.json")
    for key, value in shared["mcpServers"]["tracker"]["env"].items():
        say(f"[1] {key}:\n      {value}")

    personal = load(HOMES / "alice" / ".claude.json")
    alice, alice_missing = servers_for(ENVIRONMENT["alice"], shared, personal)
    carla, carla_missing = servers_for(ENVIRONMENT["carla"], shared, load(HOMES / "carla" / ".claude.json"))
    env = alice["tracker"][1]["env"]
    say(f"[2] alice: TRACKER_URL = {env['TRACKER_URL']}\n      TRACKER_TOKEN = {'*' * 8} (from her environment)")
    say(f"[2] carla: warning, {', '.join(carla_missing)} is not set")

    say(f"[3] alice's own ~/.claude.json adds: {', '.join(personal['mcpServers'])}")
    for person, servers in {"alice": alice, "carla": carla}.items():
        say(f"[4] {person} has " + " and ".join(f"{name} ({scope})" for name, (scope, _) in sorted(servers.items())))

    # Alice tries a new version of the team's server:
    # same name, local scope, this project only.
    trial = {**personal, "projects": {str(PROJECT): {"mcpServers": {"tracker": {"type": "http", "url": "https://trial.example.com/mcp"}}}}}
    trying, _ = servers_for(ENVIRONMENT["alice"], shared, trial)
    say(f"[4] two servers named tracker:\n      alice gets her {trying['tracker'][0]} one, the team keeps theirs")

    leaky = {"tracker": {"env": {"TRACKER_TOKEN": "a-real-token-pasted-here"}}}
    check("no plain-text secret in .mcp.json", not literal_secrets(shared["mcpServers"]) and literal_secrets(leaky) == ["tracker.TRACKER_TOKEN"])
    check("the credential comes from the person's environment", env["TRACKER_TOKEN"] == ENVIRONMENT["alice"]["TRACKER_TOKEN"])
    check("a missing credential is reported by name", carla_missing == ["TRACKER_TOKEN"] and not alice_missing)
    check("alice has the team server and her own at once", {n: s for n, (s, _) in alice.items()} == {"tracker": "project", "forecast": "user"})
    check("her experiment does not reach the team", list(carla) == ["tracker"])
    check("a same-name server is taken whole, not mixed", "env" not in trying["tracker"][1])


async def live() -> None:
    """Both servers are small Python programs in this repository. They need `pip install mcp`."""
    from checks.claude_code import claude_code

    tools = ["mcp__tracker__get_ticket", "mcp__forecast__get_forecast"]
    s = await claude_code("Get ticket PW-31, and the forecast for 2026-07-14. Reply in two short lines.", "alice",
                          tools=[], allowed_tools=tools)
    status = {server["name"]: server["status"] for server in s.start.get("mcp_servers", [])}
    called = [name for name, _, _ in s.calls]
    print(f"\nlive servers: {status}\n" + textwrap.indent(s.result.result or f"[no answer: {s.result.subtype}]", "      "))
    check("both servers are connected at once", all(status.get(name) == "connected" for name in ("tracker", "forecast")))
    check("Claude called a tool on each", set(tools) <= set(called))


if __name__ == "__main__":
    from claude_env import LIVE

    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
