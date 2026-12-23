"""
D2.4 · Who gets which server: the team's .mcp.json, a person's own ~/.claude.json, and the values from the environment

  servers_for()      the servers of one person's session, as Claude Code puts them together
  secret_findings()  a secret that somebody has written into a file, or hidden behind a default
  documented()       what servers/variables.example says about each variable

This is a model of what Claude Code does, for this page and its tests. Claude Code reads the two files by itself. The model
leaves one thing out: the guarded names that always read as empty (servers/README.md, "When a variable is missing").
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
        # Step 3: Take the value from this person's environment, else the default. With neither, Claude Code warns and
        # sends the text ${GITHUB_PAT} as it stands, so signing in fails. The warning has the name to look up.
        name, default = found.groups()
        if name in env:
            return env[name]
        if default is None:
            missing.append(name)
            return found[0]
        return default

    return REFERENCE.sub(fill, value)


def servers_for(team_file: dict, own_file: dict, env: dict[str, str], project_path: str = "") -> dict[str, Entry]:
    # Step 4: Keep what isn't for the team in your own ~/.claude.json. At the top level a server is yours in every
    # project ("user"), under a project's path only there ("local"). All are added together. When two have the same
    # name, one whole entry wins: local before project, project before user.
    local = own_file.get("projects", {}).get(project_path, {}).get("mcpServers", {})
    scopes = (("user", own_file.get("mcpServers", {})), ("project", team_file.get("mcpServers", {})), ("local", local))
    chosen = {name: (scope, settings) for scope, servers in scopes for name, settings in servers.items()}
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
    # Step 2: Write down in .mcp.json what the whole team needs. The file is in git, so everyone who clones the project
    # gets the same servers, and a token in it would reach them all. This looks for one that isn't just a ${NAME}.
    findings = []
    for server, settings in servers.items():
        for where, name, value in named_values(settings):
            if not (SECRET_NAME.search(name) or SECRET_FORM.search(value)):
                continue
            rest = re.sub(r"\$\{\w+\}|^(?:Bearer|Basic|token)\b", "", value, flags=re.I).strip()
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
