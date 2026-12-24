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


def load(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


#   Good practice: write credentials in .mcp.json as ${VAR}, so the file can be committed and shared while each person's key stays in their own environment.

#   Bad practice: pasting a real token into .mcp.json: anyone who can read the repository has it, and it stays in the git history even after you remove it.

# We define literal_secrets(): it lists (-> list[str]) the settings whose name looks like a credential (SECRET_NAME) and that hold plain text, also as the default in ${VAR:-default}.
def literal_secrets(servers: dict) -> list[str]:
    # Step 1:

    # We start an empty list, flagged, for the settings we find.
    flagged = []

    # We read each server's env and headers settings, since a token can be passed either way.
    for name, server in servers.items():
        # {**env, **headers} puts both into one dict (`**` lays a dict out key by key), so each setting is checked the same way; get() gives {} when one is missing.
        settings = {**server.get("env", {}), **server.get("headers", {})}

        # We go through each setting's name (key) and value.
        for key, value in settings.items():
            # If the name looks like a credential (SECRET_NAME) and REFERENCE finds no ${VAR} in the value, or one with a :-default (m[2]), we append it as "server.SETTING".
            if SECRET_NAME.search(key) and (not REFERENCE.search(value) or any(m[2] for m in REFERENCE.finditer(value))):
                flagged.append(f"{name}.{key}")

    # We return the settings we flagged.
    return flagged


# We define expand(): it fills in ${VAR} and ${VAR:-default} in a server's settings (value), at any depth, from the person's env; a name with no value and no default goes on `missing`.
def expand(value, env: dict, missing: list[str]):
    # If value is a dict, we call expand() again on each of its values and keep the keys (the braces are a short for loop).
    if isinstance(value, dict):
        return {k: expand(v, env, missing) for k, v in value.items()}

    # If value is a list, we call expand() again on each of its items (the brackets are a short for loop).
    if isinstance(value, list):
        return [expand(v, env, missing) for v in value]

    #   Good practice: set every ${VAR} the file needs before you start; when Claude Code warns one is unset, fix it then, or the server gets the literal ${VAR} and fails later.

    #   Bad practice: putting a real key in as the default (${TOKEN:-abc123}): it is committed like a pasted token, and every teammate quietly uses yours.

    # We define fill(): it gets one ${...} that REFERENCE found (m) and returns the text that takes its place (-> str).
    def fill(m: re.Match) -> str:
        # Step 2:

        # m.groups() gives the variable's name, and its default after ":-", or None when it has none.
        name, default = m.groups()

        # The person's own environment comes first: if it has the name, its value is used as it is, like Alice's TRACKER_TOKEN.
        if name in env:
            return env[name]

        # If the name has no value and no default (default is None), we report it and leave it as written:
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

# We define servers_for(): it returns (-> tuple) every server one person's session gets, as {name: (scope, settings)}, and the variables nobody set.
def servers_for(env: dict, project_file: dict, personal_file: dict) -> tuple[dict, list[str]]:
    # Step 3:

    # The local scope is the person's entry for this project in ~/.claude.json: "projects", then the project's path, then "mcpServers"; each get() gives {} when a level is missing.
    local = personal_file.get("projects", {}).get(str(PROJECT), {}).get("mcpServers", {})

    # We list the three scopes in order, user, project, local; the order matters for the merge below: a later scope wins a name it shares with an earlier one.
    scopes = [("user", personal_file.get("mcpServers", {})), ("project", project_file["mcpServers"]), ("local", local)]

    #   Good practice: to change a team MCP server for yourself, copy its whole entry into your local scope under the same name, because Claude Code uses one entry whole, never a mix.

    #   Bad practice: a local entry with the team server's name and only the one setting you changed: it replaces the team's whole entry, so the settings you left out are gone.

    # Step 4:

    # We put every server of every scope into one dict by name (the braces are a short for loop); a name seen again replaces the earlier entry whole, so the later scope wins.
    merged = {name: (scope, server) for scope, servers in scopes for name, server in servers.items()}

    # missing starts empty and collects every variable nobody set, so it can be reported by name.
    missing: list[str] = []

    # We return each kept server with its scope, after expand(server, env, missing) fills in its ${VAR} settings for this person, and the missing list.
    return {name: (scope, expand(server, env, missing)) for name, (scope, server) in merged.items()}, missing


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
