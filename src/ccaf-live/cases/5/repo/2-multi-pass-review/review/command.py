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


#   Good practice: Mark a file whose review run did not finish as "Not reviewed", never as clean: a failed run and a clean file both come back with no findings.

#   Bad practice: Reading a pass that ran out of turns (error_max_turns) as zero issues shows a file that nobody read as clean in the comment.

# why_unfinished(): gives a reason not to use a run's answer, or None when the answer can be used.
#   def why_unfinished(...)  makes a function with this name;
#                            Reviewer.ask() in review/multi_pass.py runs it
#                            on every answer
#   envelope: object         input: the JSON that claude -p printed:
#                            {"subtype": "success", "is_error": False,
#                            "structured_output": {"issues": [...]}}
#   -> str | None            returns a reason, "error_max_turns", or None
def why_unfinished(envelope: object) -> str | None:
    # Step 4:

    # If the run printed no JSON object (isinstance() checks it is a dict), we return "no output".
    if not isinstance(envelope, dict):
        return "no output"

    # Any subtype other than "success" means the run stopped early, for example error_max_turns, so we return that subtype (or "no output" when it is empty).
    #   envelope.get("subtype")  the subtype, None when it is missing
    #   ... or "no output"       "no output" when it is empty or None
    #   str(...)                 makes it a text
    if envelope.get("subtype") != "success":
        return str(envelope.get("subtype") or "no output")

    # An API error still says "success" in subtype, so we read is_error too and return the error with its result.
    if envelope.get("is_error"):
        return f"error: {envelope.get('result')}"

    # A finished run must hold structured_output; get() gives None when it is missing, for example in a declined request.
    answer = envelope.get("structured_output")

    # If it is not a dict with an "issues" list, we return "no structured_output".
    #   isinstance(answer, dict)  True when answer is a dict
    #   answer.get("issues")      its "issues", None when missing
    #   or                        one failed check is enough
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
