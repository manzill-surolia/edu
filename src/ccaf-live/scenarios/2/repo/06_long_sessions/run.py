"""
S2.6 · Long sessions: Explore, notes, /compact, resume and fork
Scenario 2 · Code Generation with Claude Code

WHAT THE EXAM TESTS
  - The Explore subagent keeps long search output out of the main conversation.
  - A scratchpad file keeps findings across compaction and across sessions; /compact frees space in a long session.
  - --resume <name> continues a session. Tell it which files changed: it still holds the old contents.
  - fork_session (CLI: --fork-session) copies a session, to compare two approaches from the same analysis.
  - When most tool results are out of date, a new session with a written summary beats resuming.

EXAM TRAP
  Resuming after a merge as if nothing happened. Claude then reasons about code that no longer exists.

GOOD TO KNOW
  Claude Code compacts by itself when the context fills up, and many current models have a 1M-token window. So write
  notes early: you don't always choose when a summary replaces the conversation.

RUN
  python 06_long_sessions/run.py     reads src/ and session/ beside it. No key needed.
  Then edit src/refunds.js and src/webhook.js, run it again, and see the advice change.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config_reader import tokens  # noqa: E402 - found through the line above

HERE = Path(__file__).resolve().parent
NAME = "refund-bug"
EXACT = ["PX-7731", "14999 cents", "09:12:36", "30 seconds", "amount_cents"]  # details the fix depends on


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def fingerprint(name: str) -> str:
    return hashlib.sha256(read(name).encode()).hexdigest()[:12]


def main() -> None:
    sources = sorted(p.relative_to(HERE).as_posix() for p in (HERE / "src").glob("*.js"))

    # Step 1: Let Explore do the reading. It opens the files in its own context and hands back a report, so
    # the main session keeps its space for the fix.
    print(f"Monday: claude -n {NAME}")
    print(f"[1] Explore reads {len(sources)} files, about {tokens(''.join(read(s) for s in sources))} tokens\n"
          f"      its report adds about {tokens(read('session/explore-report.md'))} to the main session")

    # Step 2: Have Claude write exact facts to a file as it finds them: ids, amounts, times, what not to touch.
    # The file is on disk, so neither a summary nor a new session can lose it.
    print(f"\n[2] session/notes.md holds {sum(e in read('session/notes.md') for e in EXACT)} of {len(EXACT)} exact details")

    # Step 3: /compact replaces the conversation with a summary, and exact values are easily lost in one. Say what
    # to keep. CLAUDE.md is read again from disk; an instruction you only typed can get lost.
    lost = [e for e in EXACT if e not in read("session/compact-summary.md")]
    print(f"[3] a sample summary (written for this page) keeps {len(EXACT) - len(lost)}. Lost:\n      {', '.join(lost)}\n"
          "      /compact keep the order id, amounts and times.\n      Details are in session/notes.md")

    # Step 4: Before you go on the next day, compare the files with the fingerprints saved at the end of the
    # session. The resumed conversation has the contents as Claude read them. Claude Code can add a note when a file
    # that Claude edited has changed, but don't count on it for a file it only read, like ledger.js here.
    # In a git repository, git diff --name-only <last commit of the session> gives the same list.
    saved = json.loads(read("session/fingerprints.json"))
    changed = [name for name, old in saved.items() if not (HERE / name).is_file() or fingerprint(name) != old]
    print(f"\nTuesday\n[4] changed since Monday: {', '.join(changed) or 'nothing'}")

    # Step 5: A few changed files: resume, and name them, so Claude reads only those again. More than half:
    # start a new session from the notes, because most of what the old one remembers is wrong now.
    session = NAME
    if len(changed) * 2 > len(saved):
        session = f"{NAME}-2"
        command = f'claude -n {session} "Read session/notes.md, then check it against the code."'
    elif changed:
        command = f'claude --resume {NAME} "Read {" and ".join(changed)} again: changed since Monday."'
    else:
        command = f"claude --resume {NAME}"
    print(f"[5] {command}")

    # Step 6: Two fixes are possible and both need the same analysis. A fork copies the conversation under a new
    # id and leaves the original alone. It doesn't copy your files: run each fork in its own git
    # worktree (a second folder with its own branch), or they overwrite each other's fix.
    print("\n[6] compare two fixes, each in its own git worktree:")
    for fix in ("a lock per order", "an idempotency key"):
        print(f'      claude --resume {session} --fork-session "Try {fix}."')


if __name__ == "__main__":
    main()
