"""
The slash commands and skills of this project and of one person.

It reads the files in .claude/ and in a home folder.
  - Who may start each one, and which of two same names wins.
  - What the text becomes once your words are filled in.
  - Which tool calls run, ask or are blocked while one runs.

Run:
  python -m checks.commands_and_skills   reads the files in .claude/,
                                         never calls Claude
"""

from __future__ import annotations

import re
import shlex
from fnmatch import fnmatchcase
from pathlib import Path

from checks import config_reader
from checks.config_reader import PROJECT

# The placeholders, as https://code.claude.com/docs/en/skills lists them.
# One pass from left to right finds the longest token first:
#   $ARGUMENTS[1] before $ARGUMENTS, and $10 whole, never $1 and a 0.
# Filled-in words are not read again, so a $1 that you type stays as it is.
PLACEHOLDER = re.compile(r"\$ARGUMENTS\[(\d+)\]|\$ARGUMENTS|\$(\d+)|\$([A-Za-z_]\w*)")


def find_commands(home: Path) -> list[dict]:
    """Every command and skill of one person and of the project."""
    found = []
    for scope, base in (("personal", home / ".claude"), ("project", PROJECT / ".claude")):
        for path in sorted((base / "commands").rglob("*.md")) + sorted((base / "skills").glob("*/SKILL.md")):
            fields, body = config_reader.read(path)
            is_skill = path.name == "SKILL.md"
            # A skill's /name is its `name` field, or else its folder.
            # A command's is its path under commands/, without .md and with
            # ":" for each "/": commands/api/endpoint.md is /api:endpoint.
            name = (fields.get("name") or path.parent.name) if is_skill else \
                ":".join(path.relative_to(base / "commands").with_suffix("").parts)
            found.append({"name": name, "scope": scope, "kind": "skill" if is_skill else "command",
                          "fields": fields, "body": body})
    return found


def who_starts(command: dict) -> str:
    # Step 1: Find out who may start each of the custom slash commands and skills: only you, or Claude too.
    #
    #   Every command and skill is in your / menu, and Claude can also start one by itself when your request matches its description. That is handy for /pr-check, but /release pushes a tag that can't be taken back, so its file says disable-model-invocation: true and only a person can start it.
    #
    #   Good practice: add disable-model-invocation: true to any command or skill whose effects can't be undone, so only a person can start it.
    #   Bad practice: leaving a release command open to Claude: when a request matches its description, Claude may start it and push a tag that can't be taken back.
    #
    #   So each one's frontmatter is read for that field, and the run prints who may start it: who_starts(command).
    # command["fields"] is the frontmatter that find_commands(home) read; disable-model-invocation: true keeps Claude from starting it.
    return "only you" if command["fields"].get("disable-model-invocation") else "you or Claude"


def hidden_by_personal(commands: list[dict]) -> list[str]:
    # Step 2: Find names used twice: make personal variants in ~/.claude/skills/ with different names.
    #
    #   Priya once copied /map-legacy into ~/.claude/skills/ on her laptop. A personal skill beats the project's skill of the same name, so when she types /map-legacy legacy/ her old copy runs, with no context: fork and no tool limits, while Tom gets the team's version. Nothing tells her.
    #
    #   Good practice: give a personal variant of a team skill its own name, so typing the team's name always runs the team's version, the same one your teammates get.
    #   Bad practice: copying a team skill into ~/.claude/skills/ under the same name: your old copy runs instead, without the team's later fixes, and you won't notice.
    #
    #   So the names in both places are compared, and the fix is a new name for her copy, its folder and its name field both: hidden_by_personal(commands).
    # The names that the project's .claude/ gives to everyone who clones the repository.
    team = [c["name"] for c in commands if c["scope"] == "project"]
    # A personal command or skill with one of those names hides the team's version, for this one person.
    return [c["name"] for c in commands if c["scope"] == "personal" and c["name"] in team]


def only_theirs(person: list[dict], other: list[dict]) -> list[str]:
    """What one person can type and the other can't: commands and skills from their own ~/.claude/."""
    return sorted({c["name"] for c in person} - {c["name"] for c in other})


def words_of(typed: str) -> list[str]:
    """The typed words, split the way a shell splits them: "two words" in quotes are one."""
    try:
        return shlex.split(typed)
    except ValueError:  # a quote that isn't closed
        return typed.split()


def prompt_for(command: dict, typed: str) -> str:
    """The command's text with what you typed filled in.

    A !`...` line is still in it: Claude Code runs that line before it
    sends the text, and puts the output in its place.
    """
    words = words_of(typed)
    names = command["fields"].get("arguments") or []
    names = names.split() if isinstance(names, str) else names
    received = False

    def fill(found: re.Match) -> str:
        nonlocal received
        index, name = found[1] or found[2], found[3]
        if name is not None and name not in names:
            return found[0]  # not one of the command's arguments, such as $HOME: left as it is
        if name is not None:  # a named argument takes the word at its place in `arguments`, or nothing
            received = True
            at = names.index(name)
            return words[at] if at < len(words) else ""
        if index is None:  # $ARGUMENTS: everything you typed
            received = True
            return typed
        if int(index) >= len(words):
            return found[0]  # counted from 0, and there is no such word: the placeholder stays
        received = True
        return words[int(index)]

    text = PLACEHOLDER.sub(fill, command["body"])
    if typed and not received:  # no placeholder took the words, so Claude Code adds them at the end
        text += f"\nARGUMENTS: {typed}\n"
    return text


def tool_list(value) -> list[str]:
    """'Edit Bash(git log *)' -> ['Edit', 'Bash(git log *)']. Commas and YAML lists work too."""
    return value if isinstance(value, list) else re.findall(r"\w+(?:\([^)]*\))?", value or "")


def covers(rule: str, call: str) -> bool:
    """`Edit` covers every edit, `Bash(git log *)` every git log command.

    Claude Code also takes a command such as `a && b` apart and checks
    each part; this function only knows simple commands.
    """
    return rule == call.split("(")[0] or fnmatchcase(call, rule) or call == rule.replace(" *)", ")")


def may_use(skill: dict, call: str) -> str:
    """What happens when Claude makes this tool call while the command or skill runs."""
    if any(covers(rule, call) for rule in tool_list(skill["fields"].get("disallowed-tools"))):
        return "blocked"
    if any(covers(rule, call) for rule in tool_list(skill["fields"].get("allowed-tools"))):
        return "runs without asking"
    return "normal permission rules"


def main() -> None:
    from demo.config_session import MAP_LEGACY_ANSWER, PRIYA, TOM, TYPED
    from explain import explained

    say = explained({
        1: "You can start all of these. Claude can too, when one fits your request, unless its file says that only you may.",
        2: "Your own commands and skills are in all your projects and nobody else's, and they beat a project one of the same name.",
        3: "What you type after the name replaces $ARGUMENTS in the file, so one command works for any path and focus.",
        4: "Each word you type has a number, from 0: $0 is the first, $1 the second. A number with no word stays as it is.",
        5: "A sub-folder becomes a prefix: api/endpoint.md is /api:endpoint. Named arguments take the words in order.",
        6: "Older docs: allowed-tools limits the tools. Today it only skips the permission prompt, for the calls it lists.",
        7: "disallowed-tools is the lock: Claude Code denies those calls while the skill runs. Here it can't edit.",
        8: "context: fork runs the skill in a subagent. What it reads stays there, and only its answer comes back to you.",
    })
    commands = find_commands(PRIYA)
    for c in commands:
        model = f", on {c['fields']['model']}" if c["fields"].get("model") else ""
        say(f"[1] /{c['name']:<13}{c['scope']:<9}{c['kind']:<8}{who_starts(c)}{model}")
    for name in hidden_by_personal(commands):
        say(f"\n[2] /{name} exists twice: Priya gets her personal one\n"
            f"      fix: rename hers (folder and name), e.g.\n      /{name}-long")
    for name in only_theirs(commands, find_commands(TOM)):
        say(f"[2] /{name} is in Priya's ~/.claude: Tom can't type it")

    team = {c["name"]: c for c in commands if c["scope"] == "project"}
    for step, name, lines in ((3, "pr-check", 4), (4, "fix-issue", 1), (5, "api:endpoint", 1)):
        say(f"\n[{step}] /{name} {TYPED[name]}   becomes")
        print("\n".join("      | " + line for line in prompt_for(team[name], TYPED[name]).splitlines()[:lines]))
        if step == 3:
            print("      Claude Code runs the ! line and puts its output\n      there. Claude sees the output, not the command.")
            print(f"      /changelog 1.4.0 has no placeholder, so it ends with\n"
                  f"      | {prompt_for(team['changelog'], '1.4.0').splitlines()[-1]}")
        if step == 4:
            print(f"      /fix-issue 412   leaves $1 as it is:\n"
                  f"      | {prompt_for(team['fix-issue'], '412').splitlines()[0]}")
    print(f"      /api:endpoint GET   leaves $path empty:\n      | {prompt_for(team['api:endpoint'], 'GET').splitlines()[0]}")

    say("\n[6] while /fix-issue 412 high runs:")
    for call in ("Bash(git switch -c fix-412)", "Bash(gh issue view 412)"):
        print(f"      {call:<29}{may_use(team['fix-issue'], call)}")
    skill = team["map-legacy"]
    say("\n[7] while /map-legacy runs:")
    for call in ("Edit(legacy/feed.js)", "Bash(git log legacy/feed.js)"):
        print(f"      {call:<29}{may_use(skill, call)}")

    # In a terminal the subagent runs in the background while you go on; background: false makes Claude wait for it.
    sources = [p.read_text(encoding="utf-8") for p in sorted((PROJECT / "legacy").glob("*.js"))]
    inline = config_reader.tokens(skill["body"] + "".join(sources) + MAP_LEGACY_ANSWER)
    say(f"\n[8] /map-legacy legacy/   (context: {skill['fields']['context']})")
    print(f"      the subagent reads {len(sources)} files, then answers\n"
          f"      a sample answer (written for this page)\n"
          f"      adds about {config_reader.tokens(MAP_LEGACY_ANSWER)} tokens to your conversation\n"
          f"      without fork, with the same answer: about {inline}")


if __name__ == "__main__":
    main()
