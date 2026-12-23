"""
E2.1 · A project CLAUDE.md that reaches the whole team
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - ./CLAUDE.md (or ./.claude/CLAUDE.md) is committed, so everyone who
    clones the project gets it.
  - ~/.claude/CLAUDE.md is personal: it applies to all your projects,
    and nobody else sees it.
  - A CLAUDE.md in a subfolder joins in when Claude works there. All the
    files are added together, broadest first. None replaces another.
  - Which files loaded? The exam's answer is /memory. In Claude Code
    today, `/context all` shows it.
  - CLAUDE.md is a request, and Claude can miss a line. Permission rules
    and hooks in .claude/settings.json are enforced by Claude Code,
    whatever Claude decides.

KEY IDEAS
  - "Claude follows our standards for everyone except the new team
    member" means the standards sit in somebody's home folder. Move them
    to the project's CLAUDE.md.
  - Choose by need. A preference goes in CLAUDE.md, a prohibition
    ("never read .env") in a deny rule, and an action that must run
    every time ("typecheck before a commit") in a hook.
  - Distractor: "the newcomer should copy a colleague's
    ~/.claude/CLAUDE.md". Wrong: the copies drift apart, and the next
    newcomer has the same problem.
  - Distractor: "write NEVER READ .env in capitals in CLAUDE.md". Wrong:
    it is still a request. A deny rule blocks the read.
  - Distractor: "the project file overrides the personal one". Wrong:
    Claude sees both. If two lines disagree, it may follow either.

RUN
  python -m checks.team_memory          works out what loads for each
                                        person, no key
  python -m checks.team_memory --live   starts real Claude Code once per
                                        person and asks it (3 short
                                        sessions)
"""

from __future__ import annotations

import json
import re
from fnmatch import fnmatch
from pathlib import Path

from checks.team import HOMES, PROJECT, TEAM, check
from explain import explained

# What the team agreed on. Each phrase must be in the project's CLAUDE.md, because that is the file that travels
# with the repository.
STANDARDS = {
    "coding": ["2-space indentation", "Money is a whole number of cents"],
    "testing": ["Every bug fix starts with a test that fails", "Tests sit beside the code"],
    "commands": ["`npm run typecheck`. A hook runs it before you commit"],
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


def is_ignored(name: str, gitignore: str) -> bool:
    """Does git leave out this file of the root folder? The last matching line decides; `!` takes a file back in."""
    ignored = False
    for line in map(str.strip, gitignore.splitlines()):
        if fnmatch(name, line.lstrip("!/").removeprefix("**/")):
            ignored = not line.startswith("!")
    return ignored


def enforced() -> tuple[list[str], dict[str, str]]:
    """What the project's settings file enforces: the deny rules, and {call: the command that runs before it}."""
    # Step 5: Two needs can't be left to a request in CLAUDE.md. "Never read .env" is a deny rule. "Typecheck before
    # a commit" is a hook, and its exit code 2 stops the commit. It names two tools, because on Windows Claude Code
    # can also use PowerShell. Claude Code carries out both, not Claude.
    settings = json.loads((PROJECT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    before = {hook.get("if", group.get("matcher", "any tool")): hook.get("command", "")
              for group in settings.get("hooks", {}).get("PreToolUse", []) for hook in group["hooks"]}
    return settings.get("permissions", {}).get("deny", []), before


def main() -> None:
    say = explained({
        1: "Team standards go in the project's CLAUDE.md. It is in git, so everyone who clones the project gets them.",
        2: "The files are added together and none replaces another. If two lines disagree, Claude has to pick one.",
        3: "Does every standard reach everyone? Carla is the useful test, because she has no personal settings at all.",
        4: "The same test finds the usual mistake: a line in one person's home folder works there, and nobody else has it.",
        5: "CLAUDE.md is a request, and Claude can miss a line. Claude Code itself enforces a deny rule and a hook.",
    })

    project_text = (PROJECT / "CLAUDE.md").read_text(encoding="utf-8")
    for topic, phrases in STANDARDS.items():
        say(f"[1] {topic}: {sum(p in project_text for p in phrases)} of {len(phrases)} in the project CLAUDE.md")

    memory = {person: memory_at_launch(person) for person in TEAM}
    for person, files in memory.items():
        say(f"[2] {person} loads: " + ", then ".join(f"{level} CLAUDE.md" for level, _, _ in files))

    # Step 3: The consistency test. For each standard, list the people whose session contains it.
    # Carla has no personal settings at all, which is what makes her the useful test.
    everything = [p for phrases in STANDARDS.values() for p in phrases]
    reached = {phrase: who_gets(phrase, memory) for phrase in everything}
    for phrase, people in reached.items():
        say(f"[3] {len(people)}/{len(TEAM)} get: {phrase[:41]}")

    # Step 4: The same test finds the usual mistake. This line was written in Alice's home folder, so it works
    # on her machine, she reports no problem, and nobody else has it.
    personal = "Show the diff first"
    only = who_gets(personal, memory)
    say(f"[4] {len(only)}/{len(TEAM)} get: {personal}\n      only {', '.join(only)}: it is in ~/.claude/CLAUDE.md")

    denied, before = enforced()
    say(f"[5] always blocked: {', '.join(denied)}")
    for call, command in before.items():
        say(f"[5] always before {call}:\n      {command}")

    sent = [text for files in memory.values() for level, _, text in files if level == "project"]
    check("the project file has coding and testing standards", all(p in project_text for p in everything))
    check("every standard reaches every team member", all(people == TEAM for people in reached.values()))
    gitignore = (PROJECT / ".gitignore").read_text(encoding="utf-8")
    check("git shares the project file: it isn't ignored", not is_ignored("CLAUDE.md", gitignore))
    check("a personal line reaches only its owner", only == ["alice"])
    check("the maintainers' comment is left out of the context", "Maintainers" in project_text and "Maintainers" not in str(sent))
    guards = [before.get(f"{shell}(git commit *)", "") for shell in ("Bash", "PowerShell")]
    check("a deny rule blocks reading .env", "Read(./.env)" in denied)
    check("a hook runs the typecheck before a commit and can stop it", all("typecheck" in g and "exit 2" in g for g in guards))


async def live() -> None:
    """No tools, so the answer can only come from the CLAUDE.md files Claude Code loaded."""
    from checks.claude_code import claude_code

    for person in TEAM:
        s = await claude_code("Which command runs before a commit, and in what unit is money stored? One sentence.",
                              person, tools=[], strict_mcp_config=True, max_turns=1)
        files = [name for name, _ in s.loaded() if name == "CLAUDE.md"]
        answer = s.result.result or f"[no answer: {s.result.subtype}]"
        print(f"\nlive {person}: {len(files)} CLAUDE.md file(s) loaded\n      {answer}")
        check(f"{person}'s session loaded the predicted files", len(files) == len(memory_at_launch(person)))
        check(f"{person}'s session knows both standards", "typecheck" in answer and "cent" in answer.lower())


if __name__ == "__main__":
    from claude_env import LIVE

    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
