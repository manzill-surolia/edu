"""
Long sessions: Explore, /compact, resume and fork.

It prints the commands for a long hunt for the double-refund bug.
  - Explore reads; the notes file keeps exact facts.
  - Changed files decide between resume and a new session.
  - A fork per fix, each in its own worktree.

Run:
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
    # Step 1: Let the Explore subagent do the reading.
    #   Why: the main session keeps its space for the fix.
    #   - Explore opens the files in its own context and hands back a report.
    return f'claude -n {name} "Use the Explore subagent: how does a refund run through {CODE}/?"'


def compact_command() -> str:
    # Step 3: Tell /compact what to keep.
    #   Why: exact values are easily lost in the summary it makes.
    #   - /compact replaces the conversation with that summary.
    #   - CLAUDE.md is read again from disk; a typed instruction can get lost.
    return f"/compact keep the order id, amounts and times.\n      Details are in {NOTES}"


def changed_since(saved: dict[str, str]) -> list[str]:
    # Step 4: Compare the files with the fingerprints saved at the session's end.
    #   Why: the resumed conversation has the files as Claude read them.
    #   - Claude Code can note a change to a file Claude edited; don't count
    #     on it for a file it only read, like ledger.ts here.
    #   - In git, git diff --name-only <last commit of the session> says it.
    return [name for name, old in saved.items() if not (PROJECT / name).is_file() or fingerprint(name) != old]


def how_to_continue(name: str, changed: list[str], read_files: int) -> tuple[str, str]:
    """Returns (session name, command)."""
    # Step 5: Resume if a few files changed; start anew if more than half did.
    #   Why: then most of what the old session remembers is wrong.
    #   - Resume, and name the changed files, so Claude reads only those.
    #   - Else start a new session from the notes.
    if len(changed) * 2 > read_files:
        return f"{name}-2", f'claude -n {name}-2 "Read {NOTES}, then check it against the code."'
    if changed:
        return name, f'claude --resume {name} "Read {" and ".join(changed)} again: changed since Monday."'
    return name, f"claude --resume {name}"


def fork_commands(session: str, fixes: dict[str, str]) -> list[str]:
    """One fork per fix, {branch: fix}: first its worktree, then the fork, started inside it."""
    # Step 6: Fork the session to try each of two fixes, each in its own worktree.
    #   Why: both fixes need the same analysis, and a fork copies it.
    #   - A fork copies the conversation under a new id; the original stays.
    #   - It doesn't copy files: give each fork a git worktree (own folder,
    #     own branch), or they overwrite each other's fix.
    #   - A fork starts where you launch it, so cd there; a new worktree is
    #     a fresh checkout, so run pnpm install in it.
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
