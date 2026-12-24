"""
C5.2 · The claude -p command of a pass, and the check that it finished

  build_command(prompt, schema)   the command as a list; the files go in on stdin
  run_claude(command, text)       start it (only with --live) and return the JSON it prints
  why_unfinished(envelope)        a reason not to use this answer, or None

Every run is a new session. Only --continue or --resume would take over what an earlier run said, and neither is used.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from claude_env import MODEL

ROOT = Path(__file__).resolve().parents[1]


def build_command(prompt: str, schema: str) -> list[str]:
    """--bare skips the repository's hooks, MCP servers and CLAUDE.md. Claude gets no tools: the files are on stdin,
    and code that says "run this" can't make anything run. The limits stop a run that doesn't come to an end."""
    shape = json.loads((ROOT / ".claude" / "schemas" / f"{schema}.json").read_text(encoding="utf-8"))
    return ["claude", "--bare", "-p", prompt,
            "--tools", "", "--setting-sources", "user",
            "--max-turns", "5", "--max-budget-usd", "1", "--model", MODEL,
            "--output-format", "json", "--json-schema", json.dumps(shape)]


def why_unfinished(envelope: object) -> str | None:
    # Step 4: Look at the run before its answer. A pass that failed found nothing either, so without this
    # check a file that nobody has read looks like a clean one. An API error says "success" in subtype,
    # so is_error counts too.
    if not isinstance(envelope, dict):
        return "no output"
    if envelope.get("subtype") != "success":
        return str(envelope.get("subtype") or "no output")  # for example error_max_turns
    if envelope.get("is_error"):
        return f"error: {envelope.get('result')}"
    answer = envelope.get("structured_output")
    if not isinstance(answer, dict) or not isinstance(answer.get("issues"), list):
        return "no structured_output"  # for example, Claude declined the request
    return None


def run_claude(command: list[str], text: str) -> dict:
    import shutil
    import subprocess

    from claude_env import require_key

    require_key()  # --bare signs in with ANTHROPIC_API_KEY only, not with your Claude Code login
    exe = shutil.which(command[0])
    if not exe:
        sys.exit("--live needs Claude Code on this computer: https://code.claude.com/docs/en/setup")
    if exe.lower().endswith((".cmd", ".bat")):  # npm on Windows: cmd.exe would cut the text at its first line break
        sys.exit("--live needs the native Windows install of Claude Code, not npm's claude.cmd: "
                 "https://code.claude.com/docs/en/setup")
    try:
        done = subprocess.run([exe, *command[1:]], input=text, cwd=ROOT, timeout=600,
                              capture_output=True, text=True, encoding="utf-8")
        return json.loads(done.stdout)  # a failed run exits with an error code but still prints its JSON
    except subprocess.TimeoutExpired:
        return {"subtype": "no answer after 10 minutes"}
    except ValueError:
        return {"subtype": f"claude printed no JSON: {(done.stderr or done.stdout).strip()[:200]}"}
