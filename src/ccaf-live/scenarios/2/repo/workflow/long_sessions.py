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
    # Step 1: Ask the Explore subagent to trace refund flow dependencies, isolating verbose exploration output.
    #
    #   Debugging the double refund starts with a lot of reading: every file in src/refunds/, the refund, the provider, the ledger and the webhook, which the main session would otherwise carry to the end. Explore opens those files in its own context and hands back a short report, so the main session keeps its space for the fix.
    #
    #   Good practice: hand broad code reading to the Explore subagent with one specific question, because only its short report comes back into your main conversation.
    #   Bad practice: reading every related file in the main session: all that text stays in context to the end, and less room is left for the fix itself.
    #
    #   So the first command names the session and asks Explore one specific question: explore_command(name).
    # -n gives the session a name, so that Tuesday's claude --resume can find it by that name.
    return f'claude -n {name} "Use the Explore subagent: how does a refund run through {CODE}/?"'


def compact_command() -> str:
    # Step 3: Use /compact to reduce context usage during extended exploration sessions, and say what it must keep.
    #
    #   /compact replaces the whole conversation with a summary, and a summary keeps the story but drops exact values: the sample summary on this page keeps one of the five details, the 30 seconds, and loses the order id, the amount, the time and the amount_cents column. CLAUDE.md is read again from disk afterwards, but an instruction you only typed can get lost.
    #
    #   Good practice: tell /compact what it must keep, such as ids, amounts and times, and keep exact values in a notes file, because a summary keeps the story, not the numbers.
    #   Bad practice: running a plain /compact in the middle of debugging: in this project's sample summary, 4 of the 5 exact details, such as the order id and amount, are gone.
    #
    #   So the /compact line names what to keep, and points to the notes file for the rest: compact_command().
    # The words after /compact steer the summary; NOTES is the file from Step 2, where the details are safe.
    return f"/compact keep the order id, amounts and times.\n      Details are in {NOTES}"


def changed_since(saved: dict[str, str]) -> list[str]:
    # Step 4: Before you resume, find the changes to previously analyzed files by comparing their fingerprints.
    #
    #   On Monday Claude read the four files in src/refunds/; by Tuesday ledger.ts has changed. The resumed conversation still holds Monday's ledger.ts: a resume brings back the old messages and tool results, not today's files, so you have to say which files to read again.
    #
    #   Good practice: before you resume a session, check which files changed since, and tell Claude to read those again, because the old conversation holds their old contents.
    #   Bad practice: resuming straight away after a teammate changed a file: Claude reasons from the version it read last time and gives answers that no longer fit the code.
    #
    #   So each file's fingerprint, saved at the end of Monday's session, is compared with the file today (in git, git diff --name-only says the same): changed_since(saved).
    # A file has changed when it is gone, or when fingerprint(name), a short code worked out from its text (the start of a SHA-256 hash), differs from the saved one.
    return [name for name, old in saved.items() if not (PROJECT / name).is_file() or fingerprint(name) != old]


def how_to_continue(name: str, changed: list[str], read_files: int) -> tuple[str, str]:
    """Returns (session name, command)."""
    # Step 5: Choose session resumption (when prior context is mostly valid), or start fresh when most files changed.
    #
    #   If only ledger.ts changed, most of Monday's conversation is still true: resume it by name and say which file to read again, so Claude re-reads that one and not all four. If more than half changed, most of what the old session remembers is wrong, and a new session that starts from the notes file is more reliable.
    #
    #   Good practice: resume when most of what Claude learned is still true, and start a fresh session from your notes when most files changed; decide by counting, not by feel.
    #   Bad practice: resuming a session whose files mostly changed: Claude keeps working from facts that are no longer true, and you spend the session correcting it.
    #
    #   So the number of changed files, against the number Claude read, decides the command to type: how_to_continue(name, changed, read_files).
    # More than half changed: a new session, refund-bug-2, that reads the notes and checks them against the code.
    if len(changed) * 2 > read_files:
        return f"{name}-2", f'claude -n {name}-2 "Read {NOTES}, then check it against the code."'
    # A few changed: claude --resume by name, with specific file changes for targeted re-analysis, so Claude reads only those again.
    if changed:
        return name, f'claude --resume {name} "Read {" and ".join(changed)} again: changed since Monday."'
    # Nothing changed: resume the session as it is.
    return name, f"claude --resume {name}"


def fork_commands(session: str, fixes: dict[str, str]) -> list[str]:
    """One fork per fix, {branch: fix}: first its worktree, then the fork, started inside it."""
    # Step 6: Use fork_session for creating independent branches from a shared analysis baseline, one per fix.
    #
    #   Two fixes are on the table, a lock per order and an idempotency key, and both need the same understanding of the bug. A fork copies the conversation under a new id and leaves the original as it was, but it doesn't copy files: two forks in one folder would overwrite each other's fix, so each gets its own git worktree, a folder with its own branch.
    #
    #   Good practice: fork a session to try each alternative fix from the same analysis, and give every fork its own git worktree, because a fork copies the conversation, not files.
    #   Bad practice: running two forks in one folder: both edit the same files, so each overwrites the other's fix and neither result can be trusted.
    #
    #   So each fix gets git worktree add, then claude --resume with --fork-session, started inside that worktree: fork_commands(session, fixes).
    # A fork starts where you launch it, so each command first goes into its own worktree with cd, then resumes with --fork-session.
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
