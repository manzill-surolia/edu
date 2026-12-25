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

# One CLAUDE.md file loaded at launch: its level, path and text, ("project", PROJECT / "CLAUDE.md", "...").
LoadedFile = tuple[str, Path, str]

# The CLAUDE.md files of one session, user level first.
LoadedFiles = list[LoadedFile]

# The deny rules of the settings file: ["Read(./.env)"].
DenyRules = list[str]

# A hook: its shell and its command, ("default shell", "npm run --silent typecheck >&2 || exit 2").
Hook = tuple[str, str]

# Each call a hook guards -> that hook: {"Bash(git commit *)": hook}.
HooksBefore = dict[str, Hook]

# What the settings file enforces: the DenyRules, then the HooksBefore.
Enforcement = tuple[DenyRules, HooksBefore]

# One slash command: its level and its file, ("project", .../test-first.md).
CommandFile = tuple[str, Path]

# Each command name -> its CommandFile: {"test-first": ("project", ...)}.
Commands = dict[str, CommandFile]


#   Good practice: keep your ~/.claude/CLAUDE.md to personal preferences that never contradict the project's file, because the model gets both and may follow either.

#   Bad practice: a personal 'use 4 spaces' against the project's '2-space indentation': both reach the model, and which one it follows can change from session to session.

# memory_at_launch(): the CLAUDE.md files Claude Code reads when a person
# starts it in the project folder: level, path and text.
#   def memory_at_launch(...)  makes a function with this name; main(),
#                              rule_loading.py and skill_isolation.py
#                              call it
#   person: str                input: whose session, "carla"
#   -> LoadedFiles             returns the files, user level first:
#                              [("project", .../CLAUDE.md, "...")]
def memory_at_launch(person: str) -> LoadedFiles:
    # Step 2:

    # The two places, user-level first: the person's ~/.claude/CLAUDE.md (home-example/ stands in for the home folder), then the project's CLAUDE.md at the root.
    #   ("user", HOMES / person / ...)  the person's own file
    #   ("project", PROJECT / ...)      the file that is in git
    places = [("user", HOMES / person / ".claude" / "CLAUDE.md"), ("project", PROJECT / "CLAUDE.md")]

    # loaded starts empty; it will hold each file that exists.
    loaded = []

    # We go through the two places in order, each with its level and path.
    for level, path in places:
        # If there is no file at the path (Carla has no home folder yet), nothing loads from there, and we go on to the next place.
        if not path.is_file():
            continue

        # We read the file as text.
        text = path.read_text(encoding="utf-8")

        # re.sub() takes out each HTML comment that starts a line, as Claude Code does.
        #   ^<!--.*?-->\n?  a comment at the start of a line, and its line
        #                   break
        #   re.S | re.M     . also matches a line break, and ^ is the start
        #                   of any line
        without_comments = re.sub(r"^<!--.*?-->\n?", "", text, flags=re.S | re.M)

        # We add the file's level, path and text to loaded.
        loaded.append((level, path, without_comments))

    # We return the files that load.
    return loaded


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

# enforced(): what the project's settings file enforces: the deny rules,
# and the hooks that run before a call.
#   def enforced()  makes a function with this name; main() and
#                   permission() in skill_isolation.py call it
#   -> Enforcement  returns the deny rules and {call: (shell, command)}:
#                   (["Read(./.env)"], {"Bash(git commit *)": (...)})
def enforced() -> Enforcement:
    # Step 5:

    # The path of the project's .claude/settings.json.
    settings_path = PROJECT / ".claude" / "settings.json"

    # We read the file as text.
    settings_text = settings_path.read_text(encoding="utf-8")

    # json.loads() turns the text into a dict.
    settings = json.loads(settings_text)

    # before starts empty; it will hold, for each call a hook guards, the hook's shell and command (the PowerShell one says "shell": "powershell", since bash syntax wouldn't parse there).
    before = {}

    # get() gives the file's "hooks", or {} when it has none.
    hooks = settings.get("hooks", {})

    # get() gives the PreToolUse groups of hooks, or [] when there are none.
    pre_tool_use = hooks.get("PreToolUse", [])

    # We go through each PreToolUse group of hooks.
    for group in pre_tool_use:
        # A group holds a matcher and its list of hooks; we go through its hooks.
        for hook in group["hooks"]:
            # The group's matcher, "Bash|PowerShell", or "any tool" when it has none.
            matcher = group.get("matcher", "any tool")

            # A hook's own "if" names the call it guards, "Bash(git commit *)"; if it has none, the matcher does.
            guarded = hook.get("if", matcher)

            # The hook's shell, or "default shell" when it names none.
            shell = hook.get("shell", "default shell")

            # The hook's command, or "" when it has none.
            command = hook.get("command", "")

            # We store the shell and the command under the call the hook guards.
            before[guarded] = (shell, command)

    # get() gives the file's "permissions", or {} when it has none.
    permissions = settings.get("permissions", {})

    # The deny rules are in permissions.deny ([] when there are none): Read(./.env) means the model's file tools can't open .env.
    denied = permissions.get("deny", [])

    # We return the deny rules and the hooks.
    return denied, before


#   Good practice: commit team prompts as .claude/commands/ files, so every teammate types the same command and the model gets the same tested instructions.

#   Bad practice: keeping a workflow the team uses in your ~/.claude/commands/: only you can type it, and teammates retype the prompt from memory, each a bit differently.

# commands_for(): the slash commands a person can type in the project,
# by name, each with its level and file.
#   def commands_for(...)  makes a function with this name; main()
#                          and live() call it
#   person: str            input: whose commands, "alice"
#   homes: Path = HOMES    input: the folder of home folders;
#                          home-example/ when left out
#   -> Commands            returns {name: (level, file)}:
#                          {"test-first": ("project", ...), ...}
def commands_for(person: str, homes: Path = HOMES) -> Commands:
    # Step 6:

    # found starts empty and collects every command by its name.
    found = {}

    # The project's .claude/commands/ comes first, then the person's ~/.claude/commands/ (under home-example/); Carla has none, so she gets only the team's.
    #   ("project", PROJECT / ...)  the team's commands, in git
    #   ("user", homes / ...)       the person's own commands
    places = [("project", PROJECT / ".claude" / "commands"), ("user", homes / person / ".claude" / "commands")]

    # We go through the two places in order, each with its level and folder.
    for level, folder in places:
        # rglob() finds every .md file in the folder and the folders inside it.
        command_files = folder.rglob("*.md")

        # sorted() puts them in order by path.
        in_order = sorted(command_files)

        # We go through the files one by one.
        for command_file in in_order:
            # The file's path from the folder: test-first.md, or api/check.md for a file in a folder api/.
            relative = command_file.relative_to(folder)

            # with_suffix("") takes off the .md: test-first, or api/check.
            without_md = relative.with_suffix("")

            # Its folders go in front of the name, with ":" between: api/check is /api:check.
            #   without_md.parts  the folders and the name: ("api", "check")
            #   ":".join(...)     one text, ":" between: "api:check"
            name = ":".join(without_md.parts)

            # We store the level and the file under the name; a name in both places keeps the personal one, read last.
            found[name] = (level, command_file)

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


# main(): works out what each person's session loads, prints each step
# with its note, then the PASS or FAIL lines.
#   def main()  makes a function with this name; it runs when the file
#               is run: python -m checks.team_memory
#   -> None     returns nothing: it prints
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

    # We go through each topic of STANDARDS (coding, testing, commands) with its phrases.
    for topic, phrases in STANDARDS.items():
        # We print how many of the topic's phrases are in the project CLAUDE.md (sum() counts the True ones).
        #   p in project_text for p in phrases  True or False per phrase
        #   sum(...)                            counts the True ones: 2
        #   len(phrases)                        how many phrases it has
        say(f"[1] {topic}: {sum(p in project_text for p in phrases)} of {len(phrases)} in the project CLAUDE.md")

    # memory_at_launch(person) gives the CLAUDE.md files that each person in TEAM loads (the braces are a short for loop).
    memory = {person: memory_at_launch(person) for person in TEAM}

    # We go through each person with the files they load.
    for person, files in memory.items():
        # We print the levels of the person's files, in order, joined with ", then ".
        #   f"{level} CLAUDE.md" for ...  "user CLAUDE.md" for each file
        #   ", then ".join(...)           one text: "user CLAUDE.md, then
        #                                 project CLAUDE.md"
        say(f"[2] {person} loads: " + ", then ".join(f"{level} CLAUDE.md" for level, _, _ in files))

    #   Good practice: test team instructions from a session with no personal settings, like a new teammate's, because the model follows only what loads in that session.

    #   Bad practice: checking instructions only on your own machine: your personal files fill the gaps, so you never see what a new teammate's session is missing.

    # Step 3:

    # everything starts empty; all the phrases of STANDARDS go in it, so each one is checked on its own.
    everything = []

    # We go through the phrases of each topic of STANDARDS.
    for phrases in STANDARDS.values():
        # We go through the topic's phrases one by one.
        for phrase in phrases:
            # We add the phrase to everything.
            everything.append(phrase)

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

    # team_commands starts as an empty set; it will hold the names that come from the project's folder.
    team_commands = set()

    # We go through each person's commands.
    for person_commands in commands.values():
        # We go through each command with its level; the file (_) isn't needed here.
        for command_name, (level, _) in person_commands.items():
            # If the command comes from the project's folder (level == "project"), it is a team command.
            if level == "project":
                team_commands.add(command_name)

    # all_names starts as an empty set; it will hold every command name once.
    all_names = set()

    # We go through each person's commands.
    for person_commands in commands.values():
        # We go through the names of that person's commands.
        for command_name in person_commands:
            # We add the name to all_names; a name already there stays once.
            all_names.add(command_name)

    # We sort all the command names, team commands first, then by name.
    #   key=lambda n: (...)     sorts each name n by the pair in brackets
    #   n not in team_commands  False for a team command, and False comes
    #                           before True
    #   n                       then the name itself, "test-first"
    names = sorted(all_names, key=lambda n: (n not in team_commands, n))

    # reach starts empty; it will hold, for each name, the people in TEAM who can type it.
    reach = {}

    # We go through the command names in their sorted order.
    for command_name in names:
        # people_with_it starts empty for this command.
        people_with_it = []

        # We go through the people of TEAM in order.
        for person in TEAM:
            # If the person's commands have this name, the person can type it.
            if command_name in commands[person]:
                people_with_it.append(person)

        # We store the list under the command's name.
        reach[command_name] = people_with_it

    # We go through each command and the people who get it.
    for name, people in reach.items():
        # If it is a team command, it comes from the project's .claude/commands/, in git.
        if name in team_commands:
            where = ".claude/commands/, in git"
        else:
            # If not, we join the names of the people who have it with ", ".
            owners = ", ".join(people)

            # And we say it comes from their own ~/.claude/commands/.
            where = f"only {owners}: ~/.claude/commands/"

        # We print the command, how many of the team get it, and where it comes from.
        say(f"[6] /{name}: {len(people)}/{len(TEAM)} get it ({where})")

    # typed holds what Carla types after /test-first: a path, and a quoted phrase that counts as one argument.
    typed = 'src/lib/nights.ts "one night too many"'

    # We look up Carla's commands.
    carla_commands = commands["carla"]

    # We look up her test-first command: its level and its file.
    test_first = carla_commands["test-first"]

    # We take its file, the second item ([1]).
    test_first_file = test_first[1]

    # fill() puts the typed words into the text of the team's test-first command file, as Carla gets it.
    prompt = fill(test_first_file, typed)

    # splitlines() cuts the prompt into lines, and [0] takes the first one.
    first_line = prompt.splitlines()[0]

    # We print what Carla typed and the first line of the prompt the model gets.
    say(f"[6] /test-first {typed}\n      Claude gets: {first_line}")

    # sent starts empty; it will hold the text of every project-level file that was loaded, to check below that the maintainers' comment is not in it.
    sent = []

    # We go through the files that each person loaded.
    for loaded in memory.values():
        # We go through those files, each with its level and text; the path (_) isn't needed here.
        for file_level, _, file_text in loaded:
            # If the file is the project's (level == "project"), we add its text to sent.
            if file_level == "project":
                sent.append(file_text)

    # check() prints PASS or FAIL: every phrase of STANDARDS is in the project file.
    #   p in project_text for p in everything  True or False for each phrase
    #   all(...)                               True when every one is True
    check("the project file has coding and testing standards", all(p in project_text for p in everything))

    # reaches_everyone starts empty; it will hold True or False for each phrase.
    reaches_everyone = []

    # We go through the people that each phrase reached.
    for people in reached.values():
        # We add True when they are the whole TEAM, in order.
        reaches_everyone.append(people == TEAM)

    # We check that every phrase reached every person in TEAM: all() is True when every item is True.
    check("every standard reaches every team member", all(reaches_everyone))

    # We read the project's .gitignore as text.
    gitignore = (PROJECT / ".gitignore").read_text(encoding="utf-8")

    # is_ignored() says whether git leaves CLAUDE.md out; it must not.
    check("git shares the project file: it isn't ignored", not is_ignored("CLAUDE.md", gitignore))

    # We check that the personal line reached only Alice.
    check("a personal line reaches only its owner", only == ["alice"])

    # We check that the project file has the "Maintainers" comment, but the loaded text doesn't: memory_at_launch() took it out.
    #   "Maintainers" in project_text  the comment is in the file
    #   and                            both sides must be true
    #   str(sent)                      the loaded texts, as one text
    check("the maintainers' comment is left out of the context", "Maintainers" in project_text and "Maintainers" not in str(sent))

    # For Bash and for PowerShell, we take the hook that guards "git commit *", or two empty texts when there is none.
    #   for tool in ("Bash", "PowerShell")  once for each of the two
    #   f"{tool}(git commit *)"             the call: "Bash(git commit *)"
    #   before.get(..., ("", ""))           its (shell, command), or two
    #                                       empty texts
    guards = [before.get(f"{tool}(git commit *)", ("", "")) for tool in ("Bash", "PowerShell")]

    # We check that the deny rule Read(./.env) is in the deny list (denied).
    check("a deny rule stops Claude's file tools reading .env", "Read(./.env)" in denied)

    # We check that both guards' commands run the typecheck and hold an exit 2, which stops the commit.
    #   for _, g in guards        g is each guard's command; _ its shell
    #   "typecheck" in g and ...  True when the command has both
    #   all(...)                  True when both guards pass
    check("a hook runs the typecheck before a commit and can stop it", all("typecheck" in g and "exit 2" in g for _, g in guards))

    # We check that the PowerShell hook names "powershell" as its shell.
    #   before.get(..., ("", ""))  the PowerShell hook, or two empty texts
    #   [0]                        its shell
    check("the PowerShell handler runs in PowerShell", before.get("PowerShell(git commit *)", ("", ""))[0] == "powershell")

    # We check that there is at least one team command, and that each one reaches the whole TEAM.
    #   bool(team_commands)         True when there is at least one
    #   reach[n] == TEAM for n ...  True or False for each team command
    #   all(...)                    True when every one reaches the TEAM
    check("every team command reaches every team member", bool(team_commands) and all(reach[n] == TEAM for n in team_commands))

    # personal_reach starts empty; it will hold who gets each command that is not the team's.
    personal_reach = []

    # We go through each command with the people who get it.
    for command_name, people_with_it in reach.items():
        # If it is not a team command, we add its people to personal_reach.
        if command_name not in team_commands:
            personal_reach.append(people_with_it)

    # We check that the commands that are not the team's come down to one, and that it reaches only Alice.
    check("a personal command reaches only its owner", personal_reach == [["alice"]])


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
