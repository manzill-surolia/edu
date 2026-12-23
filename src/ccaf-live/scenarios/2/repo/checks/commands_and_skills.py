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
  - Good to know: commands and skills are now one feature. Old command
    files still work. The guide's example /review is now the name of a
    built-in review, so pick another one.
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
from fnmatch import fnmatchcase
from pathlib import Path

from checks import config_reader
from checks.config_reader import PROJECT


def find_commands(home: Path) -> list[dict]:
    """Every command and skill of one person and of the project."""
    found = []
    for scope, base in (("personal", home / ".claude"), ("project", PROJECT / ".claude")):
        for path in sorted((base / "commands").glob("*.md")) + sorted((base / "skills").glob("*/SKILL.md")):
            fields, body = config_reader.read(path)
            is_skill = path.name == "SKILL.md"
            # A skill's /name is its `name` field, or else its folder. A command's is its file name.
            name = (fields.get("name") or path.parent.name) if is_skill else path.stem
            found.append({"name": name, "scope": scope, "kind": "skill" if is_skill else "command",
                          "fields": fields, "body": body})
    return found


def who_starts(command: dict) -> str:
    # Step 1: You can start everything in the / menu. Claude can start it too, by matching your request with the
    # description. disable-model-invocation keeps a step with side effects, like a release, in your hands.
    return "you" if command["fields"].get("disable-model-invocation") else "you or Claude"


def hidden_by_personal(commands: list[dict]) -> list[str]:
    # Step 2: Look for one name in two places. A personal skill beats the project's skill, so Priya's old copy hides
    # the team's version from her, and only from her. A personal variant needs its own name.
    team = [c["name"] for c in commands if c["scope"] == "project"]
    return [c["name"] for c in commands if c["scope"] == "personal" and c["name"] in team]


def prompt_for(command: dict, typed: str) -> str:
    """The text a command sends. This stops before the !`...` line, which only Claude Code runs."""
    return command["body"].replace("$ARGUMENTS", typed)


def tool_list(value) -> list[str]:
    """'Edit Bash(git log *)' -> ['Edit', 'Bash(git log *)']. Commas and YAML lists work too."""
    return value if isinstance(value, list) else re.findall(r"\w+(?:\([^)]*\))?", value or "")


def covers(rule: str, call: str) -> bool:
    """`Edit` covers every edit, `Bash(git log *)` every git log command. Claude Code also takes a command such as
    `a && b` apart and checks each part; this function only knows simple commands."""
    return rule == call.split("(")[0] or fnmatchcase(call, rule) or call == rule.replace(" *)", ")")


def may_use(skill: dict, call: str) -> str:
    """What happens when Claude makes this tool call while the skill runs."""
    if any(covers(rule, call) for rule in tool_list(skill["fields"].get("disallowed-tools"))):
        return "blocked"
    if any(covers(rule, call) for rule in tool_list(skill["fields"].get("allowed-tools"))):
        return "runs without asking"
    return "normal permission rules"


def main() -> None:
    from demo.config_session import MAP_LEGACY_ANSWER, PRIYA, TYPED
    from explain import explained

    say = explained({
        1: "You can start all of these. Claude can too, when one fits your request, unless its file says that only you may.",
        2: "A personal skill beats a project skill with the same name. It hides the team's version, but only from its owner.",
        3: "What you type after the name replaces $ARGUMENTS in the file, so one command works for any path and focus.",
        4: "Exam answer: allowed-tools limits the tools. Today it only skips the permission prompt; disallowed-tools blocks.",
        5: "context: fork runs the skill in a subagent. What it reads stays there, and only its answer comes back to you.",
    })
    commands = find_commands(PRIYA)
    for c in commands:
        say(f"[1] /{c['name']:<11}{c['scope']:<9}{c['kind']:<8}started by {who_starts(c)}")
    for name in hidden_by_personal(commands):
        say(f"\n[2] /{name} exists twice: Priya gets her personal one\n"
            f"      fix: rename hers (folder and name), e.g.\n      /{name}-long")

    team = {c["name"]: c for c in commands if c["scope"] == "project"}
    say(f"\n[3] /pr-check {TYPED}   becomes")
    print("\n".join("      | " + line for line in prompt_for(team["pr-check"], TYPED).splitlines()[:4]))
    print("      Claude Code runs the ! line and puts its output\n      there. Claude sees the output, not the command.")

    skill = team["map-legacy"]
    say("\n[4] while /map-legacy runs:")
    for call in ("Bash(git log legacy/feed.js)", "Edit(legacy/feed.js)", "Bash(pnpm test)"):
        print(f"      {call:<30}{may_use(skill, call)}")

    # In a terminal the subagent runs in the background while you go on; background: false makes Claude wait for it.
    sources = [p.read_text(encoding="utf-8") for p in sorted((PROJECT / "legacy").glob("*.js"))]
    inline = config_reader.tokens(skill["body"] + "".join(sources) + MAP_LEGACY_ANSWER)
    say(f"\n[5] /map-legacy legacy/   (context: {skill['fields']['context']})")
    print(f"      the subagent reads {len(sources)} files, then answers\n"
          f"      added to your conversation: about {config_reader.tokens(MAP_LEGACY_ANSWER)} tokens\n"
          f"      the same skill without fork: about {inline}")


if __name__ == "__main__":
    main()
