"""
E2.3 · A skill that runs in its own context
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A team command is a file in the project: .claude/commands/<name>.md,
    or a skill in .claude/skills/<name>/SKILL.md. Both give you /<name>.
    In ~/.claude/ they are personal.
  - `context: fork` runs it in a subagent: the search output stays there
    and only the answer comes back.
  - The subagent doesn't see your conversation, so SKILL.md has to state
    the whole task.
  - `argument-hint` tells people what to type after the name.
    `allowed-tools` is the exam's answer for limiting a skill's tools.

KEY IDEAS
  - In Claude Code today, `allowed-tools` PRE-APPROVES: those tools run
    without asking, others still follow your permissions.
    `disallowed-tools` blocks.
  - Distractor: "tell the skill to keep its answer short". Wrong: the
    files it read still fill the main conversation. Only the fork keeps
    them out.
  - Distractor: "put the instructions in CLAUDE.md". Wrong: that loads
    in every session. A skill's text loads when the skill is used.
  - Distractor: "try your own version by editing the team's SKILL.md".
    Wrong: everyone gets it. Make a copy with another name in
    ~/.claude/skills/.

RUN
  python -m checks.skill_isolation          scripted replies on the real
                                            project files, no key needed
  python -m checks.skill_isolation --live   runs /impact in real Claude
                                            Code and counts who did what
"""

from __future__ import annotations

import re
import textwrap
from fnmatch import fnmatch

from checks.stand_in import agent_loop, project_files, run_tool
from checks.team import PROJECT, check, read_frontmatter
from checks.team_memory import enforced, memory_at_launch

SKILL = PROJECT / ".claude" / "skills" / "impact" / "SKILL.md"
RULE = re.compile(r"(\w+)(?:\((?:\./)?([^)]*)\))?")  # the tool, and the calls it covers: Read, Bash(grep *), Read(./.env)


def permission(tool: str, call: str, skill: dict) -> str:
    """What happens when the skill's subagent asks for a tool. `call` is the command or path, for rules like Bash(grep *).
    What blocks is checked first and wins: the skill's own list, and the deny rules in .claude/settings.json, which no
    skill can switch off. A tool on no list isn't blocked: your permission settings decide.
    The skill allows both Grep and Bash(grep *) because Claude Code searches with one on Windows and the other on
    macOS and Linux."""
    def on(rules: str | list[str]) -> bool:
        return any(name == tool and (not pattern or fnmatch(call, pattern)) for name, pattern in RULE.findall(str(rules)))

    denied, _ = enforced()
    if on(skill.get("disallowed-tools", "")) or on(denied):
        return "blocked"
    return "runs without asking" if on(skill.get("allowed-tools", "")) else "asks you first"


def run_skill(argument: str, conversation: list, script: list, files: dict[str, str], fork: bool = True) -> tuple[list, list[str]]:
    """Run the skill. Returns the messages it worked in and what each tool call was told."""
    skill, body = read_frontmatter(SKILL)
    decisions = []
    # Step 2: With a fork, the working messages start empty: CLAUDE.md, the rules that always load (left out here)
    # and the skill's text, nothing you said before. Without one, the skill's text is added to your own conversation
    # and all its work lands there too.
    task = {"role": "user", "content": body.replace("$ARGUMENTS", argument)}
    memory = {"role": "user", "content": "\n".join(t for _, _, t in memory_at_launch("carla"))}
    work = [memory, task] if fork else conversation
    if not fork:
        conversation.append(task)

    def use_tool(name: str, args: dict) -> tuple[str, bool]:
        verdict = permission(name, args.get("file_path", ""), skill)
        decisions.append(f"{name}: {verdict}")
        if verdict != "runs without asking":
            return f"{name} did not run: {verdict}.", True
        return run_tool(name, args, files)

    answer = agent_loop(script, work, use_tool)
    if fork:
        # Step 3: The closing answer is the only thing that crosses back. The searches and file contents
        # stay in `work`, which nobody reads again.
        conversation += [{"role": "user", "content": f"/impact {argument}"}, {"role": "user", "content": answer}]
    return work, decisions


def size(messages: list) -> int:
    return sum(len(str(m["content"])) for m in messages)


def main() -> None:
    from demo.impact_replies import ANSWER, ARGUMENT, EARLIER, SCRIPT
    from explain import explained

    say = explained({
        1: "Exam answer: allowed-tools limits a skill. Today it only pre-approves; disallowed-tools and deny rules block.",
        2: "context: fork runs the skill in a subagent. It can't see what you said before, so SKILL.md states the whole task.",
        3: "Only the closing answer reaches you. Everything the subagent searched and read stays behind in the fork.",
        4: "Run the same skill without the fork to compare: now everything it reads lands in the main conversation.",
    })
    skill, _ = read_frontmatter(SKILL)
    calls = [("Read", "src/lib/nights.ts"), ("Read", ".env"), ("Bash", "grep -rn moment src"), ("Bash", "npm install"), ("Edit", "")]
    for tool, call in calls:
        say(f"[1] {tool} {call}".rstrip() + f": {permission(tool, call, skill)}")

    main_chat, inline_chat, files = list(EARLIER), list(EARLIER), project_files()
    work, decisions = run_skill(ARGUMENT, main_chat, SCRIPT, files)
    say(f"[2] fork starts with project memory and SKILL.md\n      {len(EARLIER)} earlier messages stay out")
    say("[2] " + "\n[2] ".join(dict.fromkeys(decisions)))
    say(f"[3] comes back: {len(ANSWER.splitlines())} lines, {len(ANSWER)} characters")

    # Step 4: The same skill and the same scripted replies without `context: fork`. The difference in size is
    # real file content from the project; only the choice of which files to open is scripted.
    run_skill(ARGUMENT, inline_chat, SCRIPT, files, fork=False)
    forked, inline = size(main_chat) - size(EARLIER), size(inline_chat) - size(EARLIER)
    say(f"[4] added to the main conversation:\n      with fork {forked} characters, without {inline}")

    check("the skill is in the project, so the team shares it", SKILL.is_file() and skill["context"] == "fork")
    check("the fork never saw the earlier conversation", "Ben is on holiday" not in str(work))
    check("the main conversation got only the command and answer", len(main_chat) == len(EARLIER) + 2)
    check("no file content reached the main conversation", "import moment" not in str(main_chat) and "import moment" in str(inline_chat))
    check("the edit was blocked and no file changed", "Edit: blocked" in decisions and files == project_files())


async def live() -> None:
    """Real Claude Code. Tool calls made inside the fork carry the id of the call that started it."""
    from checks.claude_code import claude_code

    s = await claude_code("/impact moment", strict_mcp_config=True)
    inside = [name for name, _, by_subagent in s.calls if by_subagent]
    outside = [name for name, _, by_subagent in s.calls if not by_subagent]
    print(f"\nlive: {len(inside)} tool calls in the fork ({', '.join(inside)}), {len(outside)} in the main conversation")
    print(textwrap.indent(s.result.result or f"[no answer: {s.result.subtype}]", "      "))
    check("Claude Code found the skill", "impact" in s.start.get("skills", []))
    check("the searching happened in the fork", bool(inside) and not outside)
    check("the skill changed no file", project_files(s.project) == project_files())


if __name__ == "__main__":
    from claude_env import LIVE

    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
