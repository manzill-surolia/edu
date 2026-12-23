"""
S2.3 · Slash commands and forked skills
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A project command is a file in .claude/commands/, a project skill a
    folder with a SKILL.md in .claude/skills/: git shares both. Personal
    ones are in ~/.claude/.
  - Frontmatter: argument-hint, allowed-tools, and context: fork, which
    runs the skill in a subagent and returns only its answer.
  - Skill or CLAUDE.md? A task you start now and then is a skill. A
    standard that always holds goes in CLAUDE.md.

KEY IDEAS
  - Exam answer: allowed-tools restricts a skill's tools. Today it only
    skips the permission question for them; disallowed-tools takes a
    tool away.
  - Good to know: commands and skills are now one feature, and command
    files still work; a sub-folder adds a prefix (/api:endpoint). $0 is
    the first word you type. Your own review.md runs as /review; without
    one, /review starts Claude Code's built-in code review.
  - Distractor: "put the command in ~/.claude/commands/ so the team gets
    it". Wrong: that folder is personal. Git shares only what is in the
    project.
  - Distractor: "run a long exploration skill without context: fork".
    Wrong: all it reads stays in the main conversation.
  - Distractor: "change the team's skill to try your own version".
    Wrong: make a personal skill, with another name.

RUN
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

# The placeholders, as https://code.claude.com/docs/en/skills lists them. One pass from left to right finds the
# longest token first: $ARGUMENTS[1] before $ARGUMENTS, and $10 whole, never $1 followed by a 0. Filled-in words
# are not read again, so a $1 that you type stays as it is.
PLACEHOLDER = re.compile(r"\$ARGUMENTS\[(\d+)\]|\$ARGUMENTS|\$(\d+)|\$([A-Za-z_]\w*)")


def find_commands(home: Path) -> list[dict]:
    """Every command and skill of one person and of the project."""
    found = []
    for scope, base in (("personal", home / ".claude"), ("project", PROJECT / ".claude")):
        for path in sorted((base / "commands").rglob("*.md")) + sorted((base / "skills").glob("*/SKILL.md")):
            fields, body = config_reader.read(path)
            is_skill = path.name == "SKILL.md"
            # A skill's /name is its `name` field, or else its folder. A command's is its path under commands/,
            # without .md and with ":" for each "/": commands/api/endpoint.md is /api:endpoint.
            name = (fields.get("name") or path.parent.name) if is_skill else \
                ":".join(path.relative_to(base / "commands").with_suffix("").parts)
            found.append({"name": name, "scope": scope, "kind": "skill" if is_skill else "command",
                          "fields": fields, "body": body})
    return found


def who_starts(command: dict) -> str:
    # Step 1: You can start everything in the / menu. Claude can start it too, by matching your request with the
    # description. disable-model-invocation keeps a step with side effects, like a release, in your hands.
    return "only you" if command["fields"].get("disable-model-invocation") else "you or Claude"


def hidden_by_personal(commands: list[dict]) -> list[str]:
    # Step 2: Look for one name in two places. A personal skill beats the project's skill, so Priya's old copy hides
    # the team's version from her, and only from her. A personal variant needs its own name.
    team = [c["name"] for c in commands if c["scope"] == "project"]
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
    """The command's text with what you typed filled in. A !`...` line is still in it: Claude Code runs that line
    before it sends the text and puts the output in its place."""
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
    """`Edit` covers every edit, `Bash(git log *)` every git log command. Claude Code also takes a command such as
    `a && b` apart and checks each part; this function only knows simple commands."""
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
        6: "Exam answer: allowed-tools limits the tools. Today it only skips the permission prompt, for the calls it lists.",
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
