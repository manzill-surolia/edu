"""
C2.1 · Team standards that reach all eight machines, not only the lead's
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Three levels of CLAUDE.md. User: ~/.claude/CLAUDE.md, on one
    machine, not in git. Project: CLAUDE.md or .claude/CLAUDE.md, in
    git, for everybody. Folder: a CLAUDE.md in a sub-folder.
  - The levels add up. No file replaces another.
  - A rule in .claude/rules/ with paths in its frontmatter loads only
    when Claude works on a file that matches.
  - "Which files did it load?" The exam's answer is /memory. Today
    /context all is the better check.

KEY IDEAS
  - Some people's Claude follows the standards and other people's
    doesn't: first ask which files load on each machine. Text that
    isn't loaded can't be followed.
  - Tests sit in many folders, so their standards go in one rule with a
    glob. Standards for one folder can go in that folder's CLAUDE.md.
  - Distractor: "make the lead's file clearer, with more examples".
    Wrong: seven people never load that file.
  - Distractor: "import ~/.claude/CLAUDE.md from the project's file".
    Wrong: ~ is a different folder on every machine.
  - Distractor: "restart Claude Code on every machine". Wrong: a new
    session reads that machine's files, and they have no standards.
  - Distractor: "copy the test standards into a CLAUDE.md in each folder
    with tests". Wrong: copies drift apart, and a new folder has none.

RUN
  python -m audit.who_gets_it   reads this project's own files and
                                never calls Claude
  For the real thing: start claude in this folder, type /context all
"""

from __future__ import annotations

from audit.memory_loader import Machine, at_launch, load, on_open
from audit.standards import Reach, bullets, check_move, team_standards, who_gets


def groups(machines: list[Machine], files_for, standards: set[str]) -> list[tuple[str, str, int]]:
    """(people, the files they load, how many standards are in those files): one entry per different answer."""
    found: dict[tuple[str, int], list[str]] = {}
    for machine in machines:
        files = files_for(machine)
        found.setdefault((", ".join(one.name for one in files), len(standards & bullets(files))), []).append(machine.name)
    return [(", ".join(names) if len(names) < 4 else f"the other {len(names)}", files, count)
            for (files, count), names in found.items()]


def show_reach(step: int, reached: list[Reach], team: int, say) -> None:
    for one in reached:
        who = f": {', '.join(one.people)}" if 0 < len(one.people) < team else ""
        when = ", when Claude opens one of" if one.brought_by else "" if who else ", from the start"
        say(f"[{step}] {one.topic:<17}{len(one.people)} of {team}{who}{when}")
        if one.brought_by:
            print(f"      {', '.join(name.rpartition('/')[2] for name in one.brought_by)}")


def main() -> None:
    from demo.ticket import OPENED, SHORTCUT, TICKET
    from explain import explained
    from machines.team import LEAD_BEFORE, after, before

    say = explained({
        1: "Which memory files load on each machine? ~ is that person's own home folder, and git never copies it.",
        2: "Count who has each standard. A line that Claude never gets can't be followed.",
        3: "~ is another folder on every machine, so this import finds a different file, or none.",
        4: "Move each standard to a place that git shares. Then check that none is lost, doubled or hidden from git.",
        5: "Everybody has the same project files now. Each person's own file still loads, before them.",
        6: "A path rule or a folder's file joins when Claude opens a file it is for. Until then it takes no room.",
        7: "Count again, with the same code as before the fix.",
    })
    standards = team_standards(LEAD_BEFORE)
    lines = {line for topic in standards.values() for line in topic}

    print("BEFORE: the standards are on the lead's laptop\n")
    team = before()
    for names, files, count in groups(team, at_launch, lines):
        say(f"[1] {names}: {files or 'no memory file'}, {count} of {len(lines)} standards")
    print()
    show_reach(2, who_gets(standards, team), len(team), say)

    say("\n[3] a shortcut: one import line in the project's file")
    for names, files, count in groups(team, lambda machine: load(machine, SHORTCUT)[1:], lines):
        print(f"      {names}: {files or 'no such file'}, {count} of {len(lines)}")

    print("\nAFTER: the standards are in the repository\n")
    team = after()
    move = check_move(standards, team)
    for topic, files in move.now_in.items():
        say(f"[4] {topic:<17}-> {', '.join(files) or 'nowhere'}")
    wrong = {"lost": move.lost, "in two files": move.twice,
             "still at home": move.at_home, "hidden from git": move.not_in_git}
    for what, found in wrong.items():
        if found:
            print(f"      {what}: {', '.join(found)}")
    if not any(wrong.values()):
        print("      none lost, doubled, left at home or hidden from git")
    print()
    for names, files, _ in groups(team, at_launch, lines):
        say(f"[5] {names}")
        print(f"      {files}")

    print(f"\nA ticket for {team[-1].name}: {TICKET}")
    in_context = at_launch(team[-1])
    for opened in OPENED:
        new = [one for one in on_open(team[-1], opened) if one not in in_context]
        in_context += new
        say(f"[6] Claude opens {opened}")
        print(f"      {'joins: ' + ', '.join(one.name for one in new) if new else 'nothing new'}")
    print(f"      {len(lines & bullets(in_context))} of {len(lines)} standards by now: no report was opened")

    print()
    reached = who_gets(standards, team)
    show_reach(7, reached, len(team), say)
    folders = {name.rpartition("/")[0] for one in reached if one.topic == "Tests" for name in one.brought_by}
    print(f"A session starts with {len(lines & bullets(at_launch(team[-1])))} of the {len(lines)} standards.")
    print(f"Tests are in {len(folders)} folders: one rule, not {len(folders)} copies.")


if __name__ == "__main__":
    main()
