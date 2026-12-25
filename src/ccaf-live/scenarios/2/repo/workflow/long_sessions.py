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

# explore_command(): the command that starts a session with a name and hands the reading to the Explore subagent.
#   def explore_command(...)  makes a function with this name; main()
#                             runs it
#   name: str                 input: the session's name, "refund-bug"
#   -> str                    returns the command, as text
def explore_command(name: str) -> str:
    # Step 1:

    # An f-string builds the claude command: -n gives the session its name, and the message asks the Explore subagent one question about the code in CODE.
    #   -n {name}  the session's name: claude -n refund-bug
    #   {CODE}/    the folder to read: src/refunds/
    return f'claude -n {name} "Use the Explore subagent: how does a refund run through {CODE}/?"'


#   Good practice: tell /compact what it must keep, such as ids, amounts and times, and keep exact values in a notes file, because a summary keeps the story, not the numbers.

#   Bad practice: running a plain /compact in the middle of debugging: in this project's sample summary, 4 of the 5 exact details, such as the order id and amount, are gone.

# compact_command(): the /compact command that says what the summary must keep.
#   def compact_command()  makes a function with this name; main() runs it
#   -> str                 returns the command, and a line under it
def compact_command() -> str:
    # Step 3:

    # An f-string writes /compact with what to keep (the order id, amounts and times), and a second line that points to the notes file, NOTES.
    #   \n       a line break, then six spaces
    #   {NOTES}  the notes file: workflow/notes/refund-bug.md
    return f"/compact keep the order id, amounts and times.\n      Details are in {NOTES}"


#   Good practice: before you resume a session, check which files changed since, and tell the model to read those again, because the old conversation holds their old contents.

#   Bad practice: resuming straight away after a teammate changed a file: the model reasons from the version it read last time and gives answers that no longer fit the code.

# changed_since(): compares each file with the fingerprint saved for it on Monday, and lists the files that changed.
#   def changed_since(...)  makes a function with this name; main() and
#                           tests/test_long_sessions.py run it
#   saved: dict[str, str]   input: each file -> its fingerprint:
#                           "src/refunds/ledger.ts": "a7b58a77a91e"
#   -> list[str]            returns the files that changed:
#                           ["src/refunds/ledger.ts"]
def changed_since(saved: dict[str, str]) -> list[str]:
    # Step 4:

    # We start an empty list for the files that changed.
    changed = []

    # We go through saved one file at a time: name is the file, old its fingerprint from Monday.
    for name, old in saved.items():
        # We make the file's path inside the project (/ joins the folder and the name).
        path = PROJECT / name

        # If the file is gone (not path.is_file()), it has changed: a file that isn't there can't be fingerprinted.
        if not path.is_file():
            # We add its name to changed.
            changed.append(name)

            # continue goes on to the next file, without a fingerprint.
            continue

        # If its fingerprint today, fingerprint(name), is not the one from Monday, the file changed, and we add its name.
        if fingerprint(name) != old:
            changed.append(name)

    # We return the names of the changed files, in the order of saved.
    return changed


#   Good practice: resume when most of what the model learned is still true, and start a fresh session from your notes when most files changed; decide by counting, not by feel.

#   Bad practice: resuming a session whose files mostly changed: the model keeps working from facts that are no longer true, and you spend the session correcting it.

# how_to_continue(): counts the changed files and picks how to go on: resume the session, or start a new one from the notes.
#   def how_to_continue(...)  makes a function with this name; main() and
#                             tests/test_long_sessions.py run it
#   name: str                 input: the session's name, "refund-bug"
#   changed: list[str]        input: the files changed since Monday:
#                             ["src/refunds/ledger.ts"]
#   read_files: int           input: how many files Explore read: 4
#   -> tuple[str, str]        returns the session's name and the command
def how_to_continue(name: str, changed: list[str], read_files: int) -> tuple[str, str]:
    # Step 5:

    # If more than half the files read have changed (len(changed) * 2 > read_files), the old session holds mostly old facts, so we start a new one.
    if len(changed) * 2 > read_files:
        # We return the new session's name, name-2 ("refund-bug-2"), and the command that starts it by reading the notes, NOTES.
        return f"{name}-2", f'claude -n {name}-2 "Read {NOTES}, then check it against the code."'

    # If a few changed, we resume the session by name, and the model reads only those files again.
    if changed:
        # We join the changed files with " and ": "src/refunds/ledger.ts".
        files_to_read = " and ".join(changed)

        # We return the same name, and claude --resume with the files to read again.
        return name, f'claude --resume {name} "Read {files_to_read} again: changed since Monday."'

    # If nothing changed, we return the command that resumes the session as it is.
    return name, f"claude --resume {name}"


#   Good practice: fork a session to try each alternative fix from the same analysis, and give every fork its own git worktree, because a fork copies the conversation, not files.

#   Bad practice: running two forks in one folder: both edit the same files, so each overwrites the other's fix and neither result can be trusted.

# fork_commands(): the commands for one fork per fix: first its own git worktree, then the fork, started inside it.
#   def fork_commands(...)  makes a function with this name; main() and
#                           tests/test_long_sessions.py run it
#   session: str            input: the session to fork, "refund-bug"
#   fixes: dict[str, str]   input: each branch -> its fix:
#                           "refund-lock": "a lock per order"
#   -> list[str]            returns two lines of commands for each fix
def fork_commands(session: str, fixes: dict[str, str]) -> list[str]:
    # Step 6:

    # For each branch and fix in fixes.items(), two f-strings make git worktree add for the branch, then cd into it and claude --resume --fork-session with the fix (the brackets are a short for loop).
    #   [... for branch, fix in ...]  one item per pair of fixes.items()
    #   f"git worktree add ..."       a new folder and branch for the fix
    #   f'cd ../{branch} && ...'      the fork, started inside that folder
    #   --fork-session                a copy of the conversation, new id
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
