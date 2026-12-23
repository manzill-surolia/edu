"""
S5.1 · Starts `claude -p`, the non-interactive Claude Code that a CI job uses

  load_prompt(name)    a prompt from prompts/, without its notes for people
  load_rules()         REVIEW.md the same way: what every review here gets
  load_schema(name)    a JSON schema from schemas/
  run(cmd, replay)     run one command and return the JSON envelope it prints

  python -m runner.claude_cli prompts/review_diff.md    print files as Claude gets them (the workflow does this)

Without --live nothing is started: run() reads a saved envelope from replays/ instead. Those files were
written by hand in the shape `--output-format json` prints, so their cost and time fields are 0.
With --live it starts the real `claude` command, which signs in with your key or your Claude Code login.
"""

from __future__ import annotations

import json
import re
import sys
import textwrap
from pathlib import Path

from claude_env import LIVE  # importing it also loads .env, and `claude` inherits the key

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "claude -p" if LIVE else "saved reply"
# Claude Code's own /code-review reads this file by itself. `claude -p` with a prompt of yours doesn't.
REVIEW_RULES = ROOT / "REVIEW.md"


def for_claude(*paths: str) -> str:
    """Project files as Claude gets them: without their <!-- notes for people -->, which Claude doesn't need."""
    texts = [(ROOT / path).read_text(encoding="utf-8") for path in paths]
    return "\n\n".join(re.sub(r"<!--.*?-->\n?", "", text, flags=re.S).strip() for text in texts)


def load_prompt(name: str) -> str:
    """A prompt. The note at its top says who sends it and what the code adds; Claude gets only the prompt."""
    return for_claude(f"prompts/{name}.md")


def load_rules() -> str:
    """REVIEW.md, the same text in every run here and in the workflow, so what is tested is what reviews get."""
    return for_claude(REVIEW_RULES.name)


def load_schema(name: str) -> dict:
    return json.loads((ROOT / "schemas" / f"{name}.json").read_text(encoding="utf-8"))


def run(cmd: list[str], replay: str, stdin: str = "", cwd: Path = ROOT) -> dict:
    """Run a `claude -p ... --output-format json` command and return the object it prints."""
    if not LIVE:
        return json.loads((ROOT / "replays" / f"{replay}.json").read_text(encoding="utf-8"))

    import shutil
    import subprocess

    exe = shutil.which(cmd[0])
    if not exe:
        sys.exit("--live needs Claude Code on this computer: https://code.claude.com/docs/en/setup")
    if exe.lower().endswith((".cmd", ".bat")):  # npm on Windows: cmd.exe would cut the prompt at its first line break
        sys.exit("--live needs the native Windows install of Claude Code, not npm's claude.cmd: "
                 "https://code.claude.com/docs/en/setup")
    done = subprocess.run([exe, *cmd[1:]], input=stdin, cwd=cwd, timeout=900,
                          capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(done.stdout)  # a failed run exits non-zero but still prints its JSON
    except ValueError:
        sys.exit(f"claude exited {done.returncode} without JSON: {(done.stderr or done.stdout).strip()[:300]}")


def note(text: str) -> None:
    """Print indented text, wrapped to fit a narrow terminal."""
    print(textwrap.fill(text, 56, initial_indent=" " * 6, subsequent_indent=" " * 8, break_on_hyphens=False))


if __name__ == "__main__":  # the workflow gets the same text as your computer
    print(for_claude(*sys.argv[1:]))
