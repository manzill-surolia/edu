"""
The claude -p command of a pass, and the check that it finished.

  build_command(prompt, schema)  the command; the files go in on stdin
  run_claude(command, text)      start it (--live only), return its JSON
  why_unfinished(envelope)       a reason not to use this answer, or None

Every run is a new session.
  - Only --continue or --resume would take over an earlier run's words.
  - Neither is used.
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
    # Step 4: Use a pass's structured_output only when its run finished: a failed pass must not look like a clean file.
    #
    #   Pass 1 makes 14 runs, one per file, and any one of them can fail, for example by running out of turns, and then it has no structured_output, the JSON answer that follows the schema. A failed run finds nothing, just like a run over a file with no bugs. If we read both the same way, a file that nobody read would look clean in the comment.
    #
    #   Good practice: Mark a file whose Claude run did not finish as "Not reviewed", never as clean: a failed run and a clean file both come back with no findings.
    #   Bad practice: Reading a pass that ran out of turns (error_max_turns) as zero issues shows a file that nobody read as clean in the comment.
    #
    #   So each answer is checked before it is used, and a run that didn't finish gets a reason, which goes on the comment as "Not reviewed", from why_unfinished(envelope).
    # No JSON at all: claude didn't start, or printed something else.
    if not isinstance(envelope, dict):
        return "no output"
    # Any subtype other than "success" means the run stopped early, for example error_max_turns.
    if envelope.get("subtype") != "success":
        return str(envelope.get("subtype") or "no output")
    # An API error still says "success" in subtype, so is_error is read too.
    if envelope.get("is_error"):
        return f"error: {envelope.get('result')}"
    # A finished run must hold structured_output with an issues list; for example, a declined request has none.
    answer = envelope.get("structured_output")
    if not isinstance(answer, dict) or not isinstance(answer.get("issues"), list):
        return "no structured_output"
    # None means the answer can be used, even when its issues list is empty.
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
