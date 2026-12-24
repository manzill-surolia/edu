"""
Who gets which server: the team's file, a person's own, the environment.

  servers_for()      one person's servers, put together as Claude Code does
  secret_findings()  a secret written into a file, or hidden in a default
  documented()       what servers/variables.example says of each variable

A model of what Claude Code does, for this page and its tests.
  - Claude Code reads .mcp.json and ~/.claude.json by itself.
  - The model leaves out the guarded names that always read as empty
    (servers/README.md, "When a variable is missing").
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

PROJECT = Path(__file__).resolve().parents[1]
REFERENCE = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")  # ${VAR} or ${VAR:-default}
SECRET_NAME = re.compile(r"token|key|secret|passw|credential|authorization|(?:^|[-_])pat$", re.I)
SECRET_FORM = re.compile(r"\b(?:gh[pousr]_|github_pat_|xox[abp]-)\w{8,}")  # how GitHub's and Slack's tokens begin


@dataclass(frozen=True)
class Entry:
    scope: str  # "project": from .mcp.json. "user" and "local": from the person's own ~/.claude.json
    settings: dict  # with the variables filled in
    missing: tuple[str, ...]  # variables that are not set and have no default


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def expand(value, env: dict[str, str], missing: list[str]):
    """The settings of one server with every ${VAR} filled in, at any depth."""
    if isinstance(value, dict):
        return {name: expand(part, env, missing) for name, part in value.items()}
    if isinstance(value, list):
        return [expand(part, env, missing) for part in value]
    if not isinstance(value, str):
        return value

    def fill(found: re.Match) -> str:
        # Step 3: Use environment variable expansion: ${GITHUB_PAT} is filled from each person's own environment.
        #
        #   This is credential management without committing secrets: .mcp.json says only which variable holds the token, and each developer sets it on their own computer. On Lena's first day GITHUB_PAT isn't set, so the header goes out as it stands, "Bearer ${GITHUB_PAT}", and GitHub refuses the sign-in with HTTP 400.
        #
        #   Good practice: Write secrets in shared config as ${VAR}, keep ${VAR:-default} for harmless values, and tell each person which variables to set in their own environment.
        #   Bad practice: Assuming an unset ${VAR} stops the server: Claude Code still loads it, with a warning, and the literal ${VAR} text goes out, so the sign-in fails.
        #
        #   So a value that is set wins, a default after :- comes next, and a name with neither is noted as missing, for the warning and for variables.example: fill(found) does it for every ${...} that expand(value, env, missing) meets.
        # REFERENCE matched ${NAME} or ${NAME:-default}; found.groups() gives the name, and the default or None.
        name, default = found.groups()
        # A value in this person's env wins.
        if name in env:
            return env[name]
        # No value and no default: the reference stays as written, and missing gets the name for the warning.
        if default is None:
            missing.append(name)
            return found[0]
        # Else the default, such as python in ${LARKWAY_PYTHON:-python}.
        return default

    return REFERENCE.sub(fill, value)


def servers_for(team_file: dict, own_file: dict, env: dict[str, str], project_path: str = "") -> dict[str, Entry]:
    # Step 4: Configure personal/experimental MCP servers in user-scoped ~/.claude.json, beside the team's file.
    #
    #   MCP server scoping decides who gets a server. Priya is trying out a data-model server that the team doesn't need: in .mcp.json it would reach everybody, so it stays in her own ~/.claude.json, which git never sees. Personal/experimental servers at its top level are hers in every project (user scope); under a project's path, only there (local scope).
    #
    #   Good practice: Keep personal or experimental MCP servers in your own ~/.claude.json (user or local scope), so trying one out doesn't hand it to the whole team.
    #   Bad practice: Adding a server you are only trying out to the team's .mcp.json: everyone who pulls the project is offered it, and its tools join their sessions.
    #
    #   All the lists add up, and for one name one whole entry wins, local over project over user: servers_for(team_file, own_file, env, project_path) puts one person's servers together, as Claude Code does.
    # The local servers stand under "projects", at this project's path, in the person's own file.
    local = own_file.get("projects", {}).get(project_path, {}).get("mcpServers", {})
    # In the order user, project, local: a later scope's entry for the same name replaces the earlier one whole.
    scopes = (("user", own_file.get("mcpServers", {})), ("project", team_file.get("mcpServers", {})), ("local", local))
    chosen = {name: (scope, settings) for scope, servers in scopes for name, settings in servers.items()}
    # expand(settings, env, missing) fills in the variables; each Entry keeps its scope and the variables still missing.
    entries = {}
    for name, (scope, settings) in sorted(chosen.items()):
        missing: list[str] = []
        filled = expand(settings, env, missing)
        entries[name] = Entry(scope, filled, tuple(dict.fromkeys(missing)))
    return entries


def named_values(settings: dict):
    """Everything in a server's settings that has a name: (where, name, value)."""
    for part in ("env", "headers"):
        for name, value in (settings.get(part) or {}).items():
            yield f"{part}.{name}", name, str(value)
    option = ""
    for word in map(str, settings.get("args") or []):
        yield "args", option, word  # --token abc
        name, _, value = word.partition("=")
        yield "args", name, value  # --token=abc
        option = word if word.startswith("-") else ""
    url = settings.get("url") or ""
    yield "url", "", url
    address = urlsplit(url)
    for name, value in parse_qsl(address.query):
        yield f"url ?{name}=", name, value
    if "@" in address.netloc:
        yield "url", "password", address.netloc.rpartition("@")[0].rpartition(":")[2]


def secret_findings(servers: dict) -> list[str]:
    # Step 2: Configure shared MCP servers in project-scoped .mcp.json, with no authentication tokens written in it.
    #
    #   The team's file sits in git, so whoever clones the project gets the same two servers, claims and github, without copying anything by hand. But a token written into it would reach everybody too, and stay in git's history, so a secret may only appear as a name such as ${GITHUB_PAT}, which each person's own environment fills in.
    #
    #   Good practice: Let a check fail any .mcp.json value that looks like a key unless its secret part is only a ${VAR}, so a pasted token is caught before git keeps it for good.
    #   Bad practice: Writing a token into .mcp.json: it reaches everyone who clones the project, and it stays in git's history even after you delete it.
    #
    #   So every value that looks like a secret must be nothing but a ${NAME}: secret_findings(servers) reports each one that isn't, and an empty default such as ${GITHUB_PAT:-} too.
    findings = []
    for server, settings in servers.items():
        # named_values(settings) yields every value that has a name: env, headers, args, and the parts of a url.
        for where, name, value in named_values(settings):
            # Only a value whose name sounds secret (SECRET_NAME) or that looks like a GitHub or Slack token (SECRET_FORM) is checked.
            if not (SECRET_NAME.search(name) or SECRET_FORM.search(value)):
                continue
            # Take out every ${NAME} and a leading Bearer: whatever is left was written in plain text.
            rest = re.sub(r"\$\{\w+\}|^(?:Bearer|Basic|token)\b", "", value, flags=re.I).strip()
            # ${NAME:-} would quietly become empty, so nobody would be told that the variable is missing.
            if re.fullmatch(r"\$\{\w+:-\}", rest):
                findings.append(f"{server} {where} has an empty default, so nobody is told that the variable is missing")
            elif rest:
                findings.append(f"{server} {where} is plain text")
    return list(dict.fromkeys(findings))


def documented(text: str) -> dict[str, str]:
    """The variables of an example file, each with the comment lines right above it."""
    notes, found = [], {}
    for line in text.splitlines():
        if line.startswith("#"):
            notes.append(line.lstrip("# "))
            continue
        name, equals, _ = line.partition("=")
        if equals:
            found[name.strip()] = " ".join(notes)
        notes = []
    return found


def variables_in(servers: dict) -> dict[str, bool]:
    """Every variable that these servers name: True when it can be left out, because it has a default everywhere."""
    optional: dict[str, bool] = {}
    for found in REFERENCE.finditer(json.dumps(servers)):
        optional[found[1]] = optional.get(found[1], True) and found[2] is not None
    return optional
