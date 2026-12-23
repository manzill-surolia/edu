"""
E2.1 · A project CLAUDE.md that reaches the whole team
Exercise 2 · Configure Claude Code for a Team Development Workflow

WHAT THE EXAM TESTS
  - ./CLAUDE.md (or ./.claude/CLAUDE.md) is committed, so everyone who clones the project gets it.
  - ~/.claude/CLAUDE.md is personal: it applies to all your projects and nobody else sees it.
  - The files are added together, broadest first. A project file does not replace a personal one.

EXAM TRAP
  "Claude follows our standards for everyone except the new team member." The standards sit in somebody's
  ~/.claude/CLAUDE.md. Move them to the project's CLAUDE.md; don't ask the newcomer to copy a file.

RUN
  python step1_project_memory.py          works out what loads for each person, no key needed
  python step1_project_memory.py --live   starts real Claude Code once per person and asks it (3 short sessions)
"""

from __future__ import annotations

import re
from pathlib import Path

from claude_env import LIVE
from team import HOMES, PROJECT, TEAM, check, claude_code

# Step 1: What the team agreed on. Each phrase must be in the project's CLAUDE.md, because that is the file
# that travels with the repository. They are concrete enough to check: a command to run, a unit, a file name.
STANDARDS = {
    "coding": ["2-space indentation", "Money is a whole number of cents"],
    "testing": ["Every bug fix starts with a test that fails", "Tests sit beside the code"],
    "commands": ["`npm run typecheck`. Run it and the tests before every commit"],
}


def memory_at_launch(person: str) -> list[tuple[str, Path, str]]:
    """The CLAUDE.md files Claude Code reads when `person` starts it in the project folder."""
    # Step 2: Personal file first, project file after it. Both are kept: nothing is overridden, so two files that
    # disagree leave Claude to pick one. HTML comments are notes for people and are taken out first.
    places = [("user", HOMES / person / ".claude" / "CLAUDE.md"), ("project", PROJECT / "CLAUDE.md")]
    return [(level, path, re.sub(r"^<!--.*?-->\n?", "", path.read_text(encoding="utf-8"), flags=re.S | re.M))
            for level, path in places if path.is_file()]


def who_gets(phrase: str, memory: dict[str, list]) -> list[str]:
    return [person for person, files in memory.items() if any(phrase in text for _, _, text in files)]


def main() -> None:
    project_text = (PROJECT / "CLAUDE.md").read_text(encoding="utf-8")
    for topic, phrases in STANDARDS.items():
        print(f"[1] {topic}: {sum(p in project_text for p in phrases)} of {len(phrases)} in the project CLAUDE.md")

    memory = {person: memory_at_launch(person) for person in TEAM}
    for person, files in memory.items():
        print(f"[2] {person} loads: " + ", then ".join(f"{level} CLAUDE.md" for level, _, _ in files))

    # Step 3: The consistency test. For each standard, list the people whose session contains it.
    # Carla has no personal settings at all, which is what makes her the useful test.
    everything = [p for phrases in STANDARDS.values() for p in phrases]
    reached = {phrase: who_gets(phrase, memory) for phrase in everything}
    for phrase, people in reached.items():
        print(f"[3] {len(people)}/{len(TEAM)} get: {phrase[:41]}")

    # Step 4: The same test finds the usual mistake. This line was written in Alice's home folder, so it works
    # on her machine, she reports no problem, and nobody else has it.
    personal = "Show the diff first"
    only = who_gets(personal, memory)
    print(f"[4] {len(only)}/{len(TEAM)} get: {personal}\n      only {', '.join(only)}: it is in ~/.claude/CLAUDE.md")

    copies = {text for files in memory.values() for level, _, text in files if level == "project"}
    check("the project file has coding and testing standards", all(p in project_text for p in everything))
    check("every standard reaches every team member", all(people == TEAM for people in reached.values()))
    check("git shares the project file: it isn't ignored", "CLAUDE.md" not in (PROJECT / ".gitignore").read_text(encoding="utf-8").split())
    check("a personal line reaches only its owner", only == ["alice"])
    check("the maintainers' comment is left out of the context", "Maintainers" not in copies.pop())


async def live() -> None:
    """No tools, so the answer can only come from the CLAUDE.md files Claude Code loaded."""
    for person in TEAM:
        s = await claude_code("Which command must I run before a commit, and in what unit is money stored? One sentence.",
                              person, tools=[], strict_mcp_config=True, max_turns=1)
        files = [name for name, _ in s.loaded() if name == "CLAUDE.md"]
        answer = s.result.result or f"[no answer: {s.result.subtype}]"
        print(f"\nlive {person}: {len(files)} CLAUDE.md file(s) loaded\n      {answer}")
        check(f"{person}'s session loaded the predicted files", len(files) == len(memory_at_launch(person)))
        check(f"{person}'s session knows both standards", "typecheck" in answer and "cent" in answer.lower())


if __name__ == "__main__":
    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
