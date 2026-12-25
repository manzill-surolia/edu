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


#   Good practice: add disable-model-invocation: true to any command or skill whose effects can't be undone, so only a person can start it.

#   Bad practice: leaving a release command open to the model: when a request matches its description, the model may start it and push a tag that can't be taken back.

# who_starts(): reads one command or skill and says who may start it.
#   def who_starts(...)  makes a function with this name; main() runs it
#                        for each command and skill
#   command: dict        input: one command or skill, as find_commands()
#                        gives it: {"name": "release", "fields": {...}}
#   -> str               returns who may start it: "only you"
def who_starts(command: dict) -> str:
    # Step 1:

    # If the frontmatter sets disable-model-invocation to true, only a person may start it, so we return "only you" (a guard clause: the function stops here).
    #   command["fields"]                 the frontmatter, as a dict
    #   .get("disable-model-invocation")  its value: True, or None
    #                                     when the field is missing
    if command["fields"].get("disable-model-invocation"):
        return "only you"

    # Otherwise the model may start it too, when a request matches its description, so we return the text that says you or the model may start it.
    return "you or Claude"


#   Good practice: give a personal variant of a team skill its own name, so typing the team's name always runs the team's version, the same one your teammates get.

#   Bad practice: copying a team skill into ~/.claude/skills/ under the same name: your old copy runs instead, without the team's later fixes, and you won't notice.

# hidden_by_personal(): lists the team's commands and skills that one person's own copies hide.
#   def hidden_by_personal(...)  makes a function with this name; main()
#                                runs it on Priya's commands
#   commands: list[dict]         input: her commands and skills and the
#                                project's, as find_commands() gives them
#   -> list[str]                 returns the hidden names: ["map-legacy"]
def hidden_by_personal(commands: list[dict]) -> list[str]:
    # Step 2:

    # We start an empty list for the names of the team's commands and skills.
    team = []

    # We go through the commands and skills one at a time, in their order.
    for c in commands:
        # If its scope is "project", it is the team's, and append() adds its name to team.
        if c["scope"] == "project":
            team.append(c["name"])

    # We start an empty list for the names that a personal copy hides.
    hidden = []

    # We go through the commands and skills again, in the same order.
    for c in commands:
        # If it is personal and the team has one of the same name, the person's copy hides the team's version, so append() adds its name to hidden.
        if c["scope"] == "personal" and c["name"] in team:
            hidden.append(c["name"])

    # We return the hidden names, for this one person.
    return hidden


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
