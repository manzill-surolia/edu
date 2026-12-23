"""
Runs `claude -p`, the non-interactive Claude Code that a CI job uses.

  run(cmd, ...)   run one command and return the JSON envelope it prints
  ask(...)        build the usual CI command, run it, and check that the run finished

Without --live nothing is started: run() reads a saved envelope from replays/ instead. Those files were
written by hand in the shape `--output-format json` prints, so their cost and time fields are 0.
With --live it starts the real `claude` command, which signs in with your key or your Claude Code login.
"""

from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

from claude_env import LIVE, MODEL  # importing it also loads .env, and `claude` inherits the key

HERE = Path(__file__).resolve().parent
PR = HERE / "pr"  # the sample pull request: Claude Code started here also loads pr/CLAUDE.md
SOURCE = "claude -p" if LIVE else "saved reply"


def load_schema(name: str) -> dict:
    return json.loads((HERE / "schemas" / f"{name}.json").read_text(encoding="utf-8"))


def note(text: str) -> None:
    """Print indented text, wrapped to fit a narrow terminal."""
    print(textwrap.fill(text, 56, initial_indent="      ", subsequent_indent="        ", break_on_hyphens=False))


def run(cmd: list[str], replay: str, stdin: str = "", cwd: Path = HERE) -> dict:
    """Run a `claude -p ... --output-format json` command and return the object it prints."""
    if not LIVE:
        return json.loads((HERE / "replays" / f"{replay}.json").read_text(encoding="utf-8"))

    import shutil
    import subprocess

    exe = shutil.which(cmd[0])
    if not exe:
        sys.exit("--live needs Claude Code on this computer: https://code.claude.com/docs/en/setup")
    done = subprocess.run([exe, *cmd[1:]], input=stdin, cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=900)
    try:
        return json.loads(done.stdout)  # a failed run exits non-zero but still prints its JSON
    except ValueError:
        sys.exit(f"claude exited {done.returncode} without JSON: {(done.stderr or done.stdout).strip()[:300]}")


def ask(prompt: str, schema: dict, replay: str, stdin: str = "", cwd: Path = HERE, check: bool = True) -> dict:
    """The command from page S5.1, with no tools: everything Claude needs is in the prompt and on stdin.
    Returns the envelope; the answer is in ["structured_output"]. check=False returns a failed run as well."""
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(schema),
           "--tools", "", "--permission-mode", "dontAsk", "--max-turns", "5", "--model", MODEL, "--strict-mcp-config"]
    envelope = run(cmd, replay, stdin, cwd)
    if check and (envelope["subtype"] != "success" or envelope["is_error"] or "structured_output" not in envelope):
        sys.exit(f"claude -p did not finish: {envelope['subtype']}: {envelope.get('result') or envelope.get('errors')}")
    return envelope
