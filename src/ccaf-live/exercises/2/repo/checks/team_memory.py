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


#   Good practice: keep your ~/.claude/CLAUDE.md to personal preferences that never contradict the project's file, because the model gets both and may follow either.

#   Bad practice: a personal 'use 4 spaces' against the project's '2-space indentation': both reach the model, and which one it follows can change from session to session.

# We define memory_at_launch(): it returns (-> list) the CLAUDE.md files Claude Code reads when `person` starts it in the project folder: level, path and text.
def memory_at_launch(person: str) -> list[tuple[str, Path, str]]:
    # Step 2:

    # The two places, user-level first: the person's ~/.claude/CLAUDE.md (home-example/ stands in for the home folder), then the project's CLAUDE.md at the root.
    places = [("user", HOMES / person / ".claude" / "CLAUDE.md"), ("project", PROJECT / "CLAUDE.md")]

    # We return level, path and text of each file that exists (path.is_file(); Carla has no home folder yet); re.sub() takes out each HTML comment that starts a line, as Claude Code does.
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


#   Good practice: turn each 'never' that must hold into a deny rule, and each 'always' into a hook, in .claude/settings.json: Claude Code enforces those, whatever the model decides.

#   Bad practice: relying on 'typecheck before you commit' in CLAUDE.md: on a long task the model can skip it and commit broken code, as nothing runs the check for it.

# We define enforced(): it returns (-> tuple) what the project's settings file enforces: the deny rules, and {call: (shell, command that runs before it)}.
def enforced() -> tuple[list[str], dict[str, tuple[str, str]]]:
    # Step 5:

    # json.loads() reads .claude/settings.json into a dict.
    settings = json.loads((PROJECT / ".claude" / "settings.json").read_text(encoding="utf-8"))

    # before starts empty; it will hold, for each call a hook guards, the hook's shell and command (the PowerShell one says "shell": "powershell", since bash syntax wouldn't parse there).
    before = {}

    # We go through each PreToolUse group of hooks; get() gives {} or [] when the file has none.
    for group in settings.get("hooks", {}).get("PreToolUse", []):
        # A group holds a matcher and its list of hooks; we go through its hooks.
        for hook in group["hooks"]:
            # A hook's own "if" names the call it guards, else the group's matcher does, else we write "any tool".
            guarded = hook.get("if", group.get("matcher", "any tool"))

            # We store the hook's shell ("default shell" when it names none) and its command under the call it guards.
            before[guarded] = (hook.get("shell", "default shell"), hook.get("command", ""))

    # We return the deny rules from permissions.deny (Read(./.env) means the model's file tools can't open .env), and the hooks.
    return settings.get("permissions", {}).get("deny", []), before


#   Good practice: commit team prompts as .claude/commands/ files, so every teammate types the same command and the model gets the same tested instructions.

#   Bad practice: keeping a workflow the team uses in your ~/.claude/commands/: only you can type it, and teammates retype the prompt from memory, each a bit differently.

# We define commands_for(): it returns (-> dict) the slash commands `person` can type in the project, as {name: (level, file)}.
def commands_for(person: str, homes: Path = HOMES) -> dict[str, tuple[str, Path]]:
    # Step 6:

    # found starts empty and collects every command by its name.
    found = {}

    # The project's .claude/commands/ comes first, then the person's ~/.claude/commands/ (under home-example/); Carla has none, so she gets only the team's.
    for level, folder in [("project", PROJECT / ".claude" / "commands"), ("user", homes / person / ".claude" / "commands")]:
        # For each .md file (rglob), its folders go in front of the name (api/check.md is /api:check); `|=` adds them to found, and a name in both keeps the personal one, read last.
        found |= {":".join(f.relative_to(folder).with_suffix("").parts): (level, f) for f in sorted(folder.rglob("*.md"))}

    # We return every command found.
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


# We define main(): it works out what each person's session loads, prints each step with its note, then the PASS or FAIL lines.
def main() -> None:
    # say() prints like print(), with the note for each step number above that step's first printed line (explained() puts it there).
    say = explained({
        1: "Team standards go in the project's CLAUDE.md. It is in git, so everyone who clones the project gets them.",
        2: "The files are added together and none replaces another. If two lines disagree, Claude has to pick one.",
        3: "Does every standard reach everyone? Carla is the useful test, because she has no personal settings at all.",
        4: "The same test finds the usual mistake: a line in one person's home folder works there, and nobody else has it.",
        5: "CLAUDE.md is a request, and Claude can miss a line. Claude Code itself enforces a deny rule and a hook.",
        6: "A command in .claude/commands/ is in git, so the whole team can type it. One in ~/.claude/commands/ is yours alone.",
    })

    # We read the project's CLAUDE.md as text.
    project_text = (PROJECT / "CLAUDE.md").read_text(encoding="utf-8")

    # For each topic of STANDARDS (coding, testing, commands), we print how many of its phrases are in the project CLAUDE.md (sum() counts the True ones).
    for topic, phrases in STANDARDS.items():
        say(f"[1] {topic}: {sum(p in project_text for p in phrases)} of {len(phrases)} in the project CLAUDE.md")

    # memory_at_launch(person) gives the CLAUDE.md files that each person in TEAM loads (the braces are a short for loop).
    memory = {person: memory_at_launch(person) for person in TEAM}

    # For each person, we print the levels of the files they load, in order, joined with ", then ".
    for person, files in memory.items():
        say(f"[2] {person} loads: " + ", then ".join(f"{level} CLAUDE.md" for level, _, _ in files))

    #   Good practice: test team instructions from a session with no personal settings, like a new teammate's, because the model follows only what loads in that session.

    #   Bad practice: checking instructions only on your own machine: your personal files fill the gaps, so you never see what a new teammate's session is missing.

    # Step 3:

    # All the phrases of STANDARDS go in one list, so each one is checked on its own (the brackets are a short for loop).
    everything = [p for phrases in STANDARDS.values() for p in phrases]

    # who_gets(phrase, memory) returns the people whose loaded CLAUDE.md files hold the phrase word for word.
    reached = {phrase: who_gets(phrase, memory) for phrase in everything}

    # We print how many of the three get each phrase (its first 41 characters): anything short of 3/3 is a standard someone misses.
    for phrase, people in reached.items():
        say(f"[3] {len(people)}/{len(TEAM)} get: {phrase[:41]}")

    #   Good practice: move any line the whole team needs out of your ~/.claude/CLAUDE.md and into the committed project CLAUDE.md, so every teammate's session gets it.

    #   Bad practice: assuming a rule works for everyone because the model follows it for you: your sessions also load your personal file, which nobody else has.

    # Step 4:

    # personal holds a line Alice wrote in her own ~/.claude/CLAUDE.md.
    personal = "Show the diff first"

    # who_gets(personal, memory) finds it in Alice's session only.
    only = who_gets(personal, memory)

    # We print who has it and the user-level file it lives in.
    say(f"[4] {len(only)}/{len(TEAM)} get: {personal}\n      only {', '.join(only)}: it is in ~/.claude/CLAUDE.md")

    # enforced() gives the deny rules and the hooks that run before a call.
    denied, before = enforced()

    # We print what the deny rules keep the model's file tools from reading.
    say(f"[5] Claude's file tools can't read: {', '.join(denied)}")

    # For each guarded call, we print the shell and the command that always runs before it.
    for call, (shell, command) in before.items():
        say(f"[5] always before {call} ({shell}):\n      {command}")

    # commands_for(person) gives the slash commands each person in TEAM can type (the braces are a short for loop).
    commands = {person: commands_for(person) for person in TEAM}

    # team_commands is the set of the names that come from the project's folder (level == "project").
    team_commands = {name for found in commands.values() for name, (level, _) in found.items() if level == "project"}

    # We sort all the command names, team commands first: the key (n not in team_commands, n) puts False before True, then goes by name.
    names = sorted({name for found in commands.values() for name in found}, key=lambda n: (n not in team_commands, n))

    # For each name, we list the people in TEAM who can type it.
    reach = {name: [person for person in TEAM if name in commands[person]] for name in names}

    # We go through each command and the people who get it.
    for name, people in reach.items():
        # We say where it comes from: the project's .claude/commands/ in git, or the people's own ~/.claude/commands/ (an if … else).
        where = ".claude/commands/, in git" if name in team_commands else f"only {', '.join(people)}: ~/.claude/commands/"

        # We print the command, how many of the team get it, and where it comes from.
        say(f"[6] /{name}: {len(people)}/{len(TEAM)} get it ({where})")

    # typed holds what Carla types after /test-first: a path, and a quoted phrase that counts as one argument.
    typed = 'src/lib/nights.ts "one night too many"'

    # fill() puts the typed words into the text of the team's test-first command file, as Carla gets it; we print the first line of the prompt the model gets.
    say(f"[6] /test-first {typed}\n      Claude gets: {fill(commands['carla']['test-first'][1], typed).splitlines()[0]}")

    # We collect the text of every project-level file that was loaded, to check below that the maintainers' comment is not in it.
    sent = [text for files in memory.values() for level, _, text in files if level == "project"]

    # check() prints PASS or FAIL: every phrase of STANDARDS is in the project file.
    check("the project file has coding and testing standards", all(p in project_text for p in everything))

    # We check that every phrase reached every person in TEAM.
    check("every standard reaches every team member", all(people == TEAM for people in reached.values()))

    # We read the project's .gitignore as text.
    gitignore = (PROJECT / ".gitignore").read_text(encoding="utf-8")

    # is_ignored() says whether git leaves CLAUDE.md out; it must not.
    check("git shares the project file: it isn't ignored", not is_ignored("CLAUDE.md", gitignore))

    # We check that the personal line reached only Alice.
    check("a personal line reaches only its owner", only == ["alice"])

    # We check that the project file has the "Maintainers" comment, but the loaded text doesn't: memory_at_launch() took it out.
    check("the maintainers' comment is left out of the context", "Maintainers" in project_text and "Maintainers" not in str(sent))

    # For Bash and for PowerShell, we take the hook that guards "git commit *", or two empty texts when there is none.
    guards = [before.get(f"{tool}(git commit *)", ("", "")) for tool in ("Bash", "PowerShell")]

    # We check that the deny rule Read(./.env) is in the deny list (denied).
    check("a deny rule stops Claude's file tools reading .env", "Read(./.env)" in denied)

    # We check that both guards' commands run the typecheck and hold an exit 2, which stops the commit.
    check("a hook runs the typecheck before a commit and can stop it", all("typecheck" in g and "exit 2" in g for _, g in guards))

    # We check that the PowerShell hook names "powershell" as its shell.
    check("the PowerShell handler runs in PowerShell", before.get("PowerShell(git commit *)", ("", ""))[0] == "powershell")

    # We check that there is at least one team command, and that each one reaches the whole TEAM.
    check("every team command reaches every team member", bool(team_commands) and all(reach[n] == TEAM for n in team_commands))

    # We check that the commands that are not the team's come down to one, and that it reaches only Alice.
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
