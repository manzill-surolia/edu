"""
S2.3 · Slash commands and forked skills: who starts them, what they may do, what they leave behind
Scenario 2 · Code Generation with Claude Code

WHAT THE EXAM TESTS
  - Project commands live in .claude/commands/, project skills in .claude/skills/<name>/SKILL.md: git shares both.
    Personal ones live under ~/.claude/.
  - Frontmatter: argument-hint, allowed-tools, context: fork (run in a subagent, return only the result).
  - Skill or CLAUDE.md? A task you start now and then is a skill. A standard that always holds is CLAUDE.md.

EXAM TRAP
  A long exploration skill without context: fork. Everything it reads stays in the main conversation.

OUT OF DATE IN THE EXAM GUIDE
  - It says allowed-tools restricts a skill. Now it only skips the permission question for the listed tools. To take a
    tool away, use disallowed-tools.
  - Commands and skills are now one feature. Old command files still work; write new ones as skills.
  - Its example is a custom /review. That name now belongs to Claude Code's own review, so pick another one.

RUN
  python 03_commands_and_skills/run.py     reads the files in 03_commands_and_skills/. No key needed.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config_reader  # noqa: E402 - found through the line above

HERE = Path(__file__).resolve().parent


def find_commands() -> list[dict]:
    found = []
    for scope, base in (("personal", HERE / "home" / ".claude"), ("project", HERE / ".claude")):
        for path in sorted((base / "commands").glob("*.md")) + sorted((base / "skills").glob("*/SKILL.md")):
            fields, body = config_reader.read(path)
            is_skill = path.name == "SKILL.md"
            # A skill's /name is its `name` field, or else its folder. A command's is its file name.
            name = (fields.get("name") or path.parent.name) if is_skill else path.stem
            found.append({"name": name, "scope": scope, "kind": "skill" if is_skill else "command",
                          "fields": fields, "body": body})
    return found


def tool_list(value) -> list[str]:
    """'Edit Bash(git log *)' -> ['Edit', 'Bash(git log *)']. Commas and YAML lists work too."""
    return value if isinstance(value, list) else re.findall(r"\w+(?:\([^)]*\))?", value or "")


def may_use(skill: dict, tool: str) -> str:
    """What happens when Claude calls `tool` while this skill runs."""
    if tool in tool_list(skill["fields"].get("disallowed-tools")):
        return "blocked"
    if tool in tool_list(skill["fields"].get("allowed-tools")):
        return "runs without asking"
    return "normal permission rules"


def main() -> None:
    # Step 1: List what the / menu offers. Claude can start a skill too, by matching your request with its
    # description. disable-model-invocation keeps a step with side effects, like a release, in your hands.
    commands = find_commands()
    for c in commands:
        who = "you" if c["fields"].get("disable-model-invocation") else "you or Claude"
        print(f"[1] /{c['name']:<11}{c['scope']:<9}{c['kind']:<8}started by {who}")

    # Step 2: Look for one name in two places. A personal skill beats the project's skill, so Priya's old copy
    # hides the team's version from her, and only from her. A personal variant needs its own name.
    for mine in (c for c in commands if c["scope"] == "personal"):
        if any(c["name"] == mine["name"] and c["scope"] == "project" for c in commands):
            print(f"\n[2] /{mine['name']} exists twice: Priya gets her personal one\n"
                  f"      fix: rename hers (folder and name), e.g.\n      /{mine['name']}-long")

    # Step 3: Typing a command sends its text as the prompt, with $ARGUMENTS replaced by what you typed after
    # the name. This script stops there: it doesn't run the !`command` line.
    check = next(c for c in commands if c["name"] == "pr-check")
    prompt = check["body"].replace("$ARGUMENTS", "src/api security")
    print("\n[3] /pr-check src/api security   becomes")
    print("\n".join("      | " + line for line in prompt.splitlines()[:4]))
    print("      Claude Code runs the ! line and puts its output\n      there. Claude sees the output, not the command.")

    # Step 4: allowed-tools saves you the permission question; disallowed-tools is the lock. Edit is locked because
    # this skill only explains. Bash isn't: a shell command can still write, but it goes through your permissions.
    skill = next(c for c in commands if c["name"] == "map-legacy" and c["scope"] == "project")
    print("\n[4] while /map-legacy runs:")
    for tool in ("Bash(git log *)", "Edit", "Bash(npm test)"):
        print(f"      {tool:<17}{may_use(skill, tool)}")

    # Step 5: context: fork starts a subagent with the skill's text as its whole prompt. It reads the files in its
    # own context and only its answer comes back. It can't see your conversation, so the text must stand alone.
    # In a terminal it runs in the background while you go on; background: false makes Claude wait for it.
    sources = [p.read_text(encoding="utf-8") for p in sorted((HERE / "legacy").glob("*.js"))]
    answer = (HERE / "sample-result.md").read_text(encoding="utf-8")
    inline = config_reader.tokens(skill["body"] + "".join(sources) + answer)
    print(f"\n[5] /map-legacy legacy/   (context: {skill['fields']['context']})")
    print(f"      the subagent reads {len(sources)} files, then answers\n"
          f"      added to your conversation: about {config_reader.tokens(answer)} tokens\n"
          f"      the same skill without fork: about {inline}")


if __name__ == "__main__":
    main()
