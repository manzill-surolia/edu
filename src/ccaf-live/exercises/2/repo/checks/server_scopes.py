"""
E2.4 · A shared MCP server and a personal one, side by side
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - .mcp.json in the project root is committed: the whole team gets the
    server.
  - ${VAR} in it is filled in from each person's environment, so the
    file never holds a secret.
  - For a standard tool such as Jira, use an existing server. Write your
    own only for what is special to your team.
  - ~/.claude.json is personal. Servers from both files are available in
    the same session, and Claude sees the tools of all of them.

KEY IDEAS
  - Share what the team needs, keep an experiment to yourself. When it
    is ready, move its entry from ~/.claude.json to .mcp.json.
  - Distractor: "add your experiment to .mcp.json". Wrong: that file is
    committed, so everyone gets it.
  - Distractor: "the repository is private, so the token can go in
    .mcp.json". Wrong: every clone has it, and it stays in the history
    after you delete it.
  - Distractor: "a personal server switches the team's servers off".
    Wrong: they are added together. Only a server with the same name
    takes the other's place.

RUN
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


def literal_secrets(servers: dict) -> list[str]:
    """Settings whose name says "secret" and that hold plain text, also as the default in ${VAR:-default}."""
    # Step 1: What the team commits. The settings that differ per person are names of variables, and only the
    # ones that aren't secret have a default. This finds a token that somebody pasted in.
    return [f"{name}.{key}" for name, server in servers.items()
            for key, value in {**server.get("env", {}), **server.get("headers", {})}.items()
            if SECRET_NAME.search(key) and (not REFERENCE.search(value) or any(m[2] for m in REFERENCE.finditer(value)))]


def expand(value, env: dict, missing: list[str]):
    """Fill in ${VAR} and ${VAR:-default} in a server's settings, at any depth."""
    if isinstance(value, dict):
        return {k: expand(v, env, missing) for k, v in value.items()}
    if isinstance(value, list):
        return [expand(v, env, missing) for v in value]

    def fill(m: re.Match) -> str:
        # Step 2: A set variable wins, then the default. With neither, Claude Code warns and passes the text
        # ${TRACKER_TOKEN} on as it is, so the server starts and fails later. Look for the warning first.
        name, default = m.groups()
        if name in env:
            return env[name]
        if default is None:
            missing.append(name)
            return m.group(0)
        return default

    return REFERENCE.sub(fill, value)


def servers_for(env: dict, project_file: dict, personal_file: dict) -> tuple[dict, list[str]]:
    """Every server one person's session gets: {name: (scope, settings)}, and the variables nobody set."""
    # Step 3: ~/.claude.json holds two personal scopes. "user" servers, at the top level, load in every project.
    # "local" ones sit under one project's path and load only there. `claude mcp add` writes "local" unless you say.
    local = personal_file.get("projects", {}).get(str(PROJECT), {}).get("mcpServers", {})
    scopes = [("user", personal_file.get("mcpServers", {})), ("project", project_file["mcpServers"]), ("local", local)]

    # Step 4: Servers from all scopes are added together. Only when two have the same name does one win:
    # local, then project, then user. The winner's whole entry is used; settings are never mixed.
    merged = {name: (scope, server) for scope, servers in scopes for name, server in servers.items()}
    missing: list[str] = []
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

    # Alice tries a new version of the team's server: same name, local scope, this project only.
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
