"""
S2.6 · Long sessions: Explore, /compact, resume and fork
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Signs of a context that got too long: inconsistent answers, and
    "typical patterns" instead of the classes Claude found earlier.
  - What helps: the Explore subagent keeps search output out, a
    scratchpad file keeps findings across sessions, and /compact frees
    space.
  - --resume <name> continues a session. Tell it which files changed: it
    still holds the old contents.
  - fork_session (CLI: --fork-session) copies a session, to compare two
    approaches from the same analysis.

KEY IDEAS
  - When most of what Claude read is out of date, a new session with a
    written summary beats resuming.
  - Claude Code also compacts by itself when the context fills up. Write
    notes early: you don't always choose when a summary replaces the
    conversation.
  - Distractor: "resume after a merge and just carry on". Wrong: Claude
    reasons about code that no longer exists.
  - Distractor: "/compact keeps everything that matters". Wrong: a
    summary loses ids, amounts and times first.
  - Distractor: "compare two fixes one after the other in one session".
    Wrong: the first attempt colours the second. Fork.

RUN
  python -m workflow.long_sessions   reads src/refunds/ and
                                     workflow/notes/, never calls Claude
  Then edit refunds.ts and webhook.ts, run it again, and see the advice
  change.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from checks.config_reader import tokens

PROJECT = Path(__file__).resolve().parents[1]
CODE = "src/refunds"
NOTES = "workflow/notes/refund-bug.md"
FINGERPRINTS = "workflow/notes/fingerprints.json"  # sample data; in a git repository use git diff --name-only


def read(name: str) -> str:
    return (PROJECT / name).read_text(encoding="utf-8")


def fingerprint(name: str) -> str:
    return hashlib.sha256(read(name).encode()).hexdigest()[:12]


def explore_command(name: str) -> str:
    # Step 1: Let Explore do the reading. It opens the files in its own context and hands back a report, so
    # the main session keeps its space for the fix.
    return f'claude -n {name} "Use the Explore subagent: how does a refund run through {CODE}/?"'


def compact_command() -> str:
    # Step 3: /compact replaces the conversation with a summary, and exact values are easily lost in one. Say what
    # to keep. CLAUDE.md is read again from disk; an instruction you only typed can get lost.
    return f"/compact keep the order id, amounts and times.\n      Details are in {NOTES}"


def changed_since(saved: dict[str, str]) -> list[str]:
    # Step 4: Before you go on the next day, compare the files with the fingerprints saved at the end of the
    # session. The resumed conversation has the contents as Claude read them. Claude Code can add a note when a file
    # that Claude edited has changed, but don't count on it for a file it only read, like ledger.ts here.
    # In a git repository, git diff --name-only <last commit of the session> gives the same list.
    return [name for name, old in saved.items() if not (PROJECT / name).is_file() or fingerprint(name) != old]


def how_to_continue(name: str, changed: list[str], read_files: int) -> tuple[str, str]:
    """Returns (session name, command)."""
    # Step 5: A few changed files: resume, and name them, so Claude reads only those again. More than half:
    # start a new session from the notes, because most of what the old one remembers is wrong now.
    if len(changed) * 2 > read_files:
        return f"{name}-2", f'claude -n {name}-2 "Read {NOTES}, then check it against the code."'
    if changed:
        return name, f'claude --resume {name} "Read {" and ".join(changed)} again: changed since Monday."'
    return name, f"claude --resume {name}"


def fork_commands(session: str, fixes: dict[str, str]) -> list[str]:
    """One fork per fix, {branch: fix}: first its worktree, then the fork, started inside it."""
    # Step 6: Two fixes are possible and both need the same analysis. A fork copies the conversation under a new
    # id and leaves the original alone. It doesn't copy your files: run each fork in its own git
    # worktree (a second folder with its own branch), or they overwrite each other's fix. A fork starts in the
    # folder you launch it from, so cd there first. A worktree is a fresh checkout: run pnpm install in it.
    return [f"git worktree add ../{branch} -b {branch}\n"
            f'cd ../{branch} && claude --resume {session} --fork-session "Try {fix}."' for branch, fix in fixes.items()]


def main() -> None:
    from demo.refund_session import COMPACT_SUMMARY, EXACT, EXPLORE_REPORT, FIXES, NAME
    from explain import explained

    say = explained({
        1: "Explore searches in its own context. The main session gets only the report and keeps its space for the fix.",
        2: "Exact facts go into a file as soon as Claude finds them. No summary and no new session can lose them there.",
        3: "/compact replaces the conversation with a summary, and exact values get lost easily. So tell it what to keep.",
        4: "The saved session still holds the files as Claude read them. Find out what changed before you go on.",
        5: "When little changed, resume and name the files to read again. When most changed, start a new session from the notes.",
        6: "Both fixes need the same analysis. A fork copies the conversation but not your files, so each needs its own folder.",
    })
    saved = json.loads(read(FINGERPRINTS))
    say(f"Monday\n[1] {explore_command(NAME)}")
    print(f"      Explore reads {len(saved)} files, about {tokens(''.join(read(s) for s in saved))} tokens\n"
          f"      a sample report (written for this page)\n      adds about {tokens(EXPLORE_REPORT)} tokens to the main session")
    say(f"\n[2] {NOTES}\n      holds {sum(e in read(NOTES) for e in EXACT)} of {len(EXACT)} exact details")
    lost = [e for e in EXACT if e not in COMPACT_SUMMARY]
    say(f"[3] a sample summary (written for this page) keeps {len(EXACT) - len(lost)}. Lost:\n      {', '.join(lost)}\n"
        f"      {compact_command()}")

    changed = changed_since(saved)
    say(f"\nTuesday\n[4] changed since Monday: {', '.join(changed) or 'nothing'}")
    session, command = how_to_continue(NAME, changed, len(saved))
    say(f"[5] {command}")
    say("\n[6] compare two fixes, each in its own git worktree:")
    for fork in fork_commands(session, FIXES):
        print("\n".join(f"      {line}" for line in fork.splitlines()))


if __name__ == "__main__":
    main()
