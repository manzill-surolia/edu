"""
E2.1 · A project CLAUDE.md that reaches the whole team
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - ./CLAUDE.md (or ./.claude/CLAUDE.md) and .claude/commands/ are
    committed, so everyone who clones the project gets them.
  - ~/.claude/CLAUDE.md and ~/.claude/commands/ are personal: they apply
    to all your projects, and nobody else sees them.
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
    it is still a request. A deny rule makes Claude Code refuse the
    read in its file tools and in cat or head; `grep -r` or a script
    can still open it; the sandbox adds an OS-level limit.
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
import shlex
from fnmatch import fnmatch
from pathlib import Path

from checks.team import HOMES, PROJECT, TEAM, check, split_frontmatter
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


def enforced() -> tuple[list[str], dict[str, tuple[str, str]]]:
    """What the project's settings file enforces: the deny rules, and {call: (shell, command that runs before it)}."""
    # Step 5: Two needs can't be left to a request in CLAUDE.md. "Never read .env" is a deny rule for Claude's file
    # tools. "Typecheck before a commit" is a hook: its exit code 2 stops the commit and sends its stderr to Claude.
    # On Windows Claude can commit with PowerShell too, so there is a handler per tool, each written for one shell.
    # The PowerShell one says "shell": "powershell"; bash syntax would not even parse in PowerShell, so that hook
    # would fail on every commit, whatever the typecheck said. Claude Code carries out both, not Claude.
    settings = json.loads((PROJECT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    before = {hook.get("if", group.get("matcher", "any tool")): (hook.get("shell", "default shell"), hook.get("command", ""))
              for group in settings.get("hooks", {}).get("PreToolUse", []) for hook in group["hooks"]}
    return settings.get("permissions", {}).get("deny", []), before


def commands_for(person: str, homes: Path = HOMES) -> dict[str, tuple[str, Path]]:
    """The slash commands `person` can type in the project: {name: (level, file)}."""
    # Step 6: A command is a Markdown file and its path gives the name: .claude/commands/ticket.md is /ticket, a file
    # in a subfolder gets the folder in front (/api:check). The project's folder is in git, so everyone has it;
    # ~/.claude/commands/ stays on one machine. With the same name in both, the personal one wins: it comes last.
    found = {}
    for level, folder in [("project", PROJECT / ".claude" / "commands"), ("user", homes / person / ".claude" / "commands")]:
        found |= {":".join(f.relative_to(folder).with_suffix("").parts): (level, f) for f in sorted(folder.rglob("*.md"))}
    return found


def fill(command: Path, typed: str) -> str:
    """The prompt Claude gets for /name followed by `typed`: the text under the frontmatter, arguments filled in.
    $ARGUMENTS is everything typed; $0, $1 ... (or $ARGUMENTS[0] ...) are single arguments, counted from 0."""
    args = shlex.split(typed)  # quotes keep words together: "one night too many" is one argument

    def one(m: re.Match) -> str:
        n = m[1] or m[2]
        return typed if n is None else args[int(n)] if int(n) < len(args) else m[0]  # a missing one is left as it is here

    return re.sub(r"\$ARGUMENTS\[(\d+)\]|\$(\d+)|\$ARGUMENTS", one, split_frontmatter(command.read_text(encoding="utf-8"))[1])


def main() -> None:
    say = explained({
        1: "Team standards go in the project's CLAUDE.md. It is in git, so everyone who clones the project gets them.",
        2: "The files are added together and none replaces another. If two lines disagree, Claude has to pick one.",
        3: "Does every standard reach everyone? Carla is the useful test, because she has no personal settings at all.",
        4: "The same test finds the usual mistake: a line in one person's home folder works there, and nobody else has it.",
        5: "CLAUDE.md is a request, and Claude can miss a line. Claude Code itself enforces a deny rule and a hook.",
        6: "A command in .claude/commands/ is in git, so the whole team can type it. One in ~/.claude/commands/ is yours alone.",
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
    say(f"[5] Claude's file tools can't read: {', '.join(denied)}")
    for call, (shell, command) in before.items():
        say(f"[5] always before {call} ({shell}):\n      {command}")

    commands = {person: commands_for(person) for person in TEAM}
    team_commands = {name for found in commands.values() for name, (level, _) in found.items() if level == "project"}
    names = sorted({name for found in commands.values() for name in found}, key=lambda n: (n not in team_commands, n))
    reach = {name: [person for person in TEAM if name in commands[person]] for name in names}
    for name, people in reach.items():
        where = ".claude/commands/, in git" if name in team_commands else f"only {', '.join(people)}: ~/.claude/commands/"
        say(f"[6] /{name}: {len(people)}/{len(TEAM)} get it ({where})")
    typed = 'src/lib/nights.ts "one night too many"'
    say(f"[6] /test-first {typed}\n      Claude gets: {fill(commands['carla']['test-first'][1], typed).splitlines()[0]}")

    sent = [text for files in memory.values() for level, _, text in files if level == "project"]
    check("the project file has coding and testing standards", all(p in project_text for p in everything))
    check("every standard reaches every team member", all(people == TEAM for people in reached.values()))
    gitignore = (PROJECT / ".gitignore").read_text(encoding="utf-8")
    check("git shares the project file: it isn't ignored", not is_ignored("CLAUDE.md", gitignore))
    check("a personal line reaches only its owner", only == ["alice"])
    check("the maintainers' comment is left out of the context", "Maintainers" in project_text and "Maintainers" not in str(sent))
    guards = [before.get(f"{tool}(git commit *)", ("", "")) for tool in ("Bash", "PowerShell")]
    check("a deny rule stops Claude's file tools reading .env", "Read(./.env)" in denied)
    check("a hook runs the typecheck before a commit and can stop it", all("typecheck" in g and "exit 2" in g for _, g in guards))
    check("the PowerShell handler runs in PowerShell", before.get("PowerShell(git commit *)", ("", ""))[0] == "powershell")
    check("every team command reaches every team member", bool(team_commands) and all(reach[n] == TEAM for n in team_commands))
    check("a personal command reaches only its owner", [p for n, p in reach.items() if n not in team_commands] == [["alice"]])


async def live() -> None:
    """No tools, so the answer can only come from the CLAUDE.md files Claude Code loaded."""
    from checks.claude_code import claude_code

    for person in TEAM:
        s = await claude_code("Which command runs before a commit, and in what unit is money stored? One sentence.",
                              person, tools=[], strict_mcp_config=True, max_turns=1)
        files = [name for name, _ in s.loaded() if name == "CLAUDE.md"]
        answer = s.result.result or f"[no answer: {s.result.subtype}]"
        offered = {name.lstrip("/") for name in s.start.get("slash_commands", [])}
        mine = set(commands_for(person))
        print(f"\nlive {person}: {len(files)} CLAUDE.md file(s) loaded, commands {', '.join(sorted(mine & offered))}\n      {answer}")
        check(f"{person}'s session loaded the predicted files", len(files) == len(memory_at_launch(person)))
        check(f"{person}'s session knows both standards", "typecheck" in answer and "cent" in answer.lower())
        check(f"{person}'s session offers the predicted commands", mine <= offered and ("diff-first" in offered) == ("diff-first" in mine))


if __name__ == "__main__":
    from claude_env import LIVE

    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
