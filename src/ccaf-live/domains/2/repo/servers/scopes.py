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


# We define expand(): it returns the settings of one server with every ${VAR} filled in, at any depth, and adds to missing each name it can't fill.
def expand(value, env: dict[str, str], missing: list[str]):
    # If the value is a dict, we expand each of its parts by calling expand() again, keeping the names (the braces are a short for loop).
    if isinstance(value, dict):
        return {name: expand(part, env, missing) for name, part in value.items()}

    # If it is a list, we expand each item the same way (the brackets are a short for loop).
    if isinstance(value, list):
        return [expand(part, env, missing) for part in value]

    # Anything that is not a text, such as a number or True, comes back as it is.
    if not isinstance(value, str):
        return value

    #   Good practice: Write secrets in shared config as ${VAR}, keep ${VAR:-default} for harmless values, and tell each person which variables to set in their own environment.

    #   Bad practice: Assuming an unset ${VAR} stops the server: Claude Code still loads it, with a warning, and the literal ${VAR} text goes out, so the sign-in fails.

    # We define fill(): it gets one ${VAR} or ${VAR:-default} that REFERENCE found, and returns the text that takes its place (-> str).
    def fill(found: re.Match) -> str:
        # Step 3:

        # We take the variable's name and its default from the match's two groups (default is None when there is no :-).
        name, default = found.groups()

        # If this person's env has a value for the name, that value wins.
        if name in env:
            return env[name]

        # If there is no value and no default, the reference stays as written, and missing gets the name for the warning.
        if default is None:
            # We add the name to missing with append.
            missing.append(name)

            # We give back the whole match (found[0]), so the ${VAR} text stays.
            return found[0]

        # Else we return the default, such as python in ${LARKWAY_PYTHON:-python}.
        return default

    # REFERENCE.sub() calls fill() for every ${...} in the text and puts in what it returns.
    return REFERENCE.sub(fill, value)


#   Good practice: Keep personal or experimental MCP servers in your own ~/.claude.json (user or local scope), so trying one out doesn't hand it to the whole team.

#   Bad practice: Adding a server you are only trying out to the team's .mcp.json: everyone who pulls the project is offered it, and its tools join their sessions.

# We define servers_for(): it puts one person's servers together as Claude Code does, and returns each server's name with its Entry (-> dict[str, Entry]).
def servers_for(team_file: dict, own_file: dict, env: dict[str, str], project_path: str = "") -> dict[str, Entry]:
    # Step 4:

    # We take the local servers: those that the person's own file keeps for this project's path (each get() gives {} when a part is missing).
    local = own_file.get("projects", {}).get(project_path, {}).get("mcpServers", {})

    # We line the scopes up in the order user, project, local, each with its servers.
    scopes = (("user", own_file.get("mcpServers", {})), ("project", team_file.get("mcpServers", {})), ("local", local))

    # We go through the scopes in that order, so a later scope's entry for the same name replaces the earlier one whole (the braces are a short for loop).
    chosen = {name: (scope, settings) for scope, servers in scopes for name, settings in servers.items()}

    # We start an empty dict for the entries.
    entries = {}

    # We go through the chosen servers in the order of their names (sorted).
    for name, (scope, settings) in sorted(chosen.items()):
        # We start an empty list for the variables this server is missing.
        missing: list[str] = []

        # expand(settings, env, missing) fills in the variables and notes the ones that can't be filled.
        filled = expand(settings, env, missing)

        # Each Entry keeps its scope, the filled settings and the variables still missing, each once (dict.fromkeys drops repeats, in order).
        entries[name] = Entry(scope, filled, tuple(dict.fromkeys(missing)))

    # We return every server's Entry.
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


#   Good practice: Let a check fail any .mcp.json value that looks like a key unless its secret part is only a ${VAR}, so a pasted token is caught before git keeps it for good.

#   Bad practice: Writing a token into .mcp.json: it reaches everyone who clones the project, and it stays in git's history even after you delete it.

# We define secret_findings(): it lists every secret-looking value in the servers' settings that is plain text or has an empty default, as a list of texts (-> list[str]).
def secret_findings(servers: dict) -> list[str]:
    # Step 2:

    # We start an empty list for the findings.
    findings = []

    # We go through every server with its settings.
    for server, settings in servers.items():
        # named_values(settings) yields every value that has a name: env, headers, args, and the parts of a url.
        for where, name, value in named_values(settings):
            # Only a value whose name sounds secret (SECRET_NAME) or that looks like a GitHub or Slack token (SECRET_FORM) is checked.
            if not (SECRET_NAME.search(name) or SECRET_FORM.search(value)):
                continue

            # We take out every ${NAME} and a leading Bearer, Basic or token with re.sub; whatever is left was written in plain text.
            rest = re.sub(r"\$\{\w+\}|^(?:Bearer|Basic|token)\b", "", value, flags=re.I).strip()

            # If all that is left is a ${NAME:-}, it would quietly become empty, so nobody would be told that the variable is missing.
            if re.fullmatch(r"\$\{\w+:-\}", rest):
                findings.append(f"{server} {where} has an empty default, so nobody is told that the variable is missing")

            # Otherwise, if anything is left, it is a secret in plain text.
            elif rest:
                findings.append(f"{server} {where} is plain text")

    # We return the findings, each once and in order (dict.fromkeys drops repeats).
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
