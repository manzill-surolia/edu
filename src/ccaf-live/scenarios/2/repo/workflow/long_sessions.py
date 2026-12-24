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


#   Good practice: hand broad code reading to the Explore subagent with one specific question, because only its short report comes back into your main conversation.

#   Bad practice: reading every related file in the main session: all that text stays in context to the end, and less room is left for the fix itself.

# We define explore_command(): it returns, as text (-> str), the command that starts a session with a name and hands the reading to Explore.
def explore_command(name: str) -> str:
    # Step 1:

    # An f-string builds the claude command: -n gives the session its name, and the message asks the Explore subagent one question about the code in CODE.
    return f'claude -n {name} "Use the Explore subagent: how does a refund run through {CODE}/?"'


#   Good practice: tell /compact what it must keep, such as ids, amounts and times, and keep exact values in a notes file, because a summary keeps the story, not the numbers.

#   Bad practice: running a plain /compact in the middle of debugging: in this project's sample summary, 4 of the 5 exact details, such as the order id and amount, are gone.

# We define compact_command(): it returns the /compact command that says what the summary must keep.
def compact_command() -> str:
    # Step 3:

    # An f-string writes /compact with what to keep (the order id, amounts and times), and a second line that points to the notes file, NOTES.
    return f"/compact keep the order id, amounts and times.\n      Details are in {NOTES}"


#   Good practice: before you resume a session, check which files changed since, and tell the model to read those again, because the old conversation holds their old contents.

#   Bad practice: resuming straight away after a teammate changed a file: the model reasons from the version it read last time and gives answers that no longer fit the code.

# We define changed_since(): it compares each file with the fingerprint saved for it, and returns the names of the files that changed.
def changed_since(saved: dict[str, str]) -> list[str]:
    # Step 4:

    # We keep each name in saved whose file is gone (not is_file()) or whose fingerprint(name) is not the old one (the brackets are a short for loop).
    return [name for name, old in saved.items() if not (PROJECT / name).is_file() or fingerprint(name) != old]


#   Good practice: resume when most of what the model learned is still true, and start a fresh session from your notes when most files changed; decide by counting, not by feel.

#   Bad practice: resuming a session whose files mostly changed: the model keeps working from facts that are no longer true, and you spend the session correcting it.

# We define how_to_continue(): it counts the changed files and returns (-> tuple) the session name and the command to go on with.
def how_to_continue(name: str, changed: list[str], read_files: int) -> tuple[str, str]:
    # Step 5:

    # If more than half the files read have changed (len(changed) * 2 > read_files), we return a new session, name-2, that starts by reading the notes.
    if len(changed) * 2 > read_files:
        return f"{name}-2", f'claude -n {name}-2 "Read {NOTES}, then check it against the code."'

    # If a few changed, we return claude --resume by name, with the changed files joined by " and ", so the model reads only those again.
    if changed:
        return name, f'claude --resume {name} "Read {" and ".join(changed)} again: changed since Monday."'

    # If nothing changed, we return the command that resumes the session as it is.
    return name, f"claude --resume {name}"


#   Good practice: fork a session to try each alternative fix from the same analysis, and give every fork its own git worktree, because a fork copies the conversation, not files.

#   Bad practice: running two forks in one folder: both edit the same files, so each overwrites the other's fix and neither result can be trusted.

# We define fork_commands(): it returns the commands for one fork per fix in fixes ({branch: fix}): first its worktree, then the fork, started inside it.
def fork_commands(session: str, fixes: dict[str, str]) -> list[str]:
    # Step 6:

    # For each branch and fix in fixes.items(), two f-strings make git worktree add for the branch, then cd into it and claude --resume --fork-session with the fix.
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
