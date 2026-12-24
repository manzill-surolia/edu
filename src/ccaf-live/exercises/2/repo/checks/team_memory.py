"""Check that the project's CLAUDE.md reaches the whole team.

It works out what Claude Code loads for each person in the team.
  - Every standard must reach Alice, Ben and Carla alike.
  - A deny rule and a hook enforce what CLAUDE.md can only ask.
  - Team commands are in git; a personal one reaches only its owner.

Run:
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

# What the team agreed on. Each phrase must be in the project's CLAUDE.md:
# that is the file that travels with the repository.
STANDARDS = {
    "coding": ["2-space indentation", "Money is a whole number of cents"],
    "testing": ["Every bug fix starts with a test that fails", "Tests sit beside the code"],
    "commands": ["`npm run typecheck`. A hook runs it before you commit"],
}


def memory_at_launch(person: str) -> list[tuple[str, Path, str]]:
    """The CLAUDE.md files Claude Code reads when `person` starts it in the project folder."""
    # Step 2: Load the CLAUDE.md configuration hierarchy: user-level (~/.claude/CLAUDE.md), then project-level (root CLAUDE.md).
    #
    #   When Alice starts Claude Code in Pinewood, two files can hold instructions for her: her own ~/.claude/CLAUDE.md, which only her machine has, and the project's CLAUDE.md, which came with the clone. Claude Code reads both and adds them together, so neither replaces the other, and if two lines disagree Claude is left to pick one.
    #
    #   Good practice: keep your ~/.claude/CLAUDE.md to personal preferences that never contradict the project's file, because Claude gets both and may follow either.
    #   Bad practice: a personal 'use 4 spaces' against the project's '2-space indentation': both reach Claude, and which one it follows can change from session to session.
    #
    #   So we list the two places, the user-level one first, keep each file that is there, and take out the HTML comments, which are notes for people: memory_at_launch(person).
    # The user-level file is in the person's home folder (home-example/ stands in for it); the project-level one is at the root of the repository.
    places = [("user", HOMES / person / ".claude" / "CLAUDE.md"), ("project", PROJECT / "CLAUDE.md")]
    # A missing file is skipped, as Carla has no home folder yet; re.sub() takes out each HTML comment, as Claude Code does before Claude sees the file.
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
    # Step 5: Turn a prohibition and an action that must run every time into enforced configuration.
    #
    #   A line in CLAUDE.md is a request, and Claude can miss it. "Never read .env" is a prohibition and "typecheck before a commit" is an action that must run every time, so both go where Claude Code carries them out itself, whatever Claude decides.
    #
    #   Good practice: turn each 'never' that must hold into a deny rule, and each 'always' into a hook, in .claude/settings.json: Claude Code enforces those, whatever Claude decides.
    #   Bad practice: relying on 'typecheck before you commit' in CLAUDE.md: on a long task Claude can skip it and commit broken code, as nothing runs the check for it.
    #
    #   So .claude/settings.json has a permission rule that denies Read(./.env), and a PreToolUse hook, a command Claude Code runs before a tool call, that runs the typecheck before every git commit and stops it with exit code 2 on an error: enforced().
    # json.loads() reads the project's .claude/settings.json, the settings file that is committed with the project.
    settings = json.loads((PROJECT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    # Each PreToolUse hook gives the call it guards (its "if"), its shell and its command; the PowerShell one says "shell": "powershell", since bash syntax wouldn't parse there.
    before = {}
    for group in settings.get("hooks", {}).get("PreToolUse", []):
        # A group holds a matcher and its list of hooks; a hook's own "if" names the call it guards, else the group's matcher does.
        for hook in group["hooks"]:
            guarded = hook.get("if", group.get("matcher", "any tool"))
            before[guarded] = (hook.get("shell", "default shell"), hook.get("command", ""))
    # The deny rules come from permissions.deny: Read(./.env) means Claude's file tools can't open .env.
    return settings.get("permissions", {}).get("deny", []), before


def commands_for(person: str, homes: Path = HOMES) -> dict[str, tuple[str, Path]]:
    """The slash commands `person` can type in the project: {name: (level, file)}."""
    # Step 6: Find project-scoped commands in .claude/commands/ (shared via version control) and the personal ones.
    #
    #   A slash command is a Markdown file whose name is the command: .claude/commands/ticket.md is /ticket. The project's folder is in git, so Alice, Ben and Carla can all type /ticket and /test-first, while Alice's /diff-first lives in her own ~/.claude/commands/ and reaches only her.
    #
    #   Good practice: commit team prompts as .claude/commands/ files, so every teammate types the same command and Claude gets the same tested instructions.
    #   Bad practice: keeping a workflow the team uses in your ~/.claude/commands/: only you can type it, and teammates retype the prompt from memory, each a bit differently.
    #
    #   So we read both folders for the person, the project's first and then the personal one, and name each command by its path: commands_for(person, homes).
    found = {}
    # The project's .claude/commands/ comes first, then the person's ~/.claude/commands/ (under home-example/); Carla has none, so she gets only the team's.
    for level, folder in [("project", PROJECT / ".claude" / "commands"), ("user", homes / person / ".claude" / "commands")]:
        # A subfolder goes in front of the name (api/check.md is /api:check); a name in both folders keeps the personal one here, as it is read last.
        found |= {":".join(f.relative_to(folder).with_suffix("").parts): (level, f) for f in sorted(folder.rglob("*.md"))}
    return found


def fill(command: Path, typed: str) -> str:
    """The prompt Claude gets for /name followed by `typed`.

    It is the text under the frontmatter, with the arguments filled in.
      - $ARGUMENTS is everything typed.
      - $0, $1 ... (or $ARGUMENTS[0] ...) are single arguments,
        counted from 0.
    """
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

    # Step 3: Verify that instructions placed at the project level are consistently applied across all team members.
    #
    #   A standard written once helps only if every session gets it: Alice's, Ben's, and Carla's, who started today with no personal settings at all, so her session holds the project's file and nothing else.
    #
    #   Good practice: test team instructions from a session with no personal settings, like a new teammate's, because Claude follows only what loads in that session.
    #   Bad practice: checking instructions only on your own machine: your personal files fill the gaps, so you never see what a new teammate's Claude is missing.
    #
    #   So for each phrase the team agreed on in STANDARDS, we look in what each person's session loads and list who has it: who_gets(phrase, memory).
    # All the phrases of STANDARDS (coding, testing, commands) go in one list, so each one is checked on its own.
    everything = [p for phrases in STANDARDS.values() for p in phrases]
    # who_gets(phrase, memory) returns the people whose loaded CLAUDE.md files hold the phrase word for word.
    reached = {phrase: who_gets(phrase, memory) for phrase in everything}
    # Each line shows how many of the three get the phrase: anything short of 3/3 is a standard someone misses.
    for phrase, people in reached.items():
        say(f"[3] {len(people)}/{len(TEAM)} get: {phrase[:41]}")

    # Step 4: Diagnose configuration hierarchy issues: a user-level line is not shared with teammates via version control.
    #
    #   Alice wrote "Show the diff first" in her own ~/.claude/CLAUDE.md. Claude follows it on her machine, so she sees no problem, but that file is not in git, so Ben and Carla never get it: a new team member not receiving instructions, for exactly this reason.
    #
    #   Good practice: move any line the whole team needs out of your ~/.claude/CLAUDE.md and into the committed project CLAUDE.md, so every teammate's Claude gets it.
    #   Bad practice: assuming a rule works for everyone because Claude follows it for you: your sessions also load your personal file, which nobody else has.
    #
    #   So we run the same test on her line and name who has it; a line the whole team needs belongs in the project's CLAUDE.md instead: who_gets(personal, memory).
    # The line comes from home-example/alice/.claude/CLAUDE.md, which stands in for her ~/.claude/CLAUDE.md.
    personal = "Show the diff first"
    # who_gets(personal, memory) finds it in Alice's session only.
    only = who_gets(personal, memory)
    # The printed line names who has it and the user-level file it lives in.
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
