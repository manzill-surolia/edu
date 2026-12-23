"""
E2.3 · A skill that runs in its own context
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A skill is .claude/skills/<name>/SKILL.md and gives you /<name>,
    like a command file; committed, the whole team has it.
  - `context: fork` runs it in a subagent: the search output stays there
    and only the answer comes back.
  - The subagent doesn't see your conversation, so SKILL.md has to state
    the whole task.
  - `argument-hint` tells people what to type after the name.
    `allowed-tools` is the exam's answer for limiting a skill's tools.

KEY IDEAS
  - In Claude Code today, `allowed-tools` PRE-APPROVES: those tools run
    without asking, others still follow your permissions (reading and
    searching never ask in the project). `disallowed-tools` blocks.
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

import json
import re
import textwrap
from fnmatch import fnmatch

from checks.stand_in import agent_loop, project_files, run_tool
from checks.team import PROJECT, check, read_frontmatter
from checks.team_memory import enforced, memory_at_launch

SKILL = PROJECT / ".claude" / "skills" / "impact" / "SKILL.md"
RULE = re.compile(r"(\w+)(?:\((?:\./)?([^)]*)\))?")  # the tool, and the calls it covers: Read, Bash(npm test *), Read(./.env)
READ_ONLY = {"Read", "Grep", "Glob"}  # never ask for a path in the project folder
READ_ONLY_COMMANDS = {"ls", "cat", "head", "tail", "grep", "find", "wc"}  # some of Claude Code's built-in read-only set


def permission(tool: str, call: str, skill: dict) -> str:
    """What happens when the skill's subagent asks for a tool, on a path in the project folder. `call` is the command
    or path, for rules like Bash(npm test *). What blocks is checked first and wins: the skill's own list, and the deny
    rules in .claude/settings.json, which no skill can switch off. Reading and searching then run without asking,
    listed or not. Only after that does `allowed-tools` matter: it saves a question. Anything else asks you first
    (in the default permission mode)."""
    def on(rules: str | list[str]) -> bool:
        return any(name == tool and (not pattern or fnmatch(call, pattern)) for name, pattern in RULE.findall(str(rules)))

    denied, _ = enforced()
    if on(skill.get("disallowed-tools", "")) or on(denied):
        return "blocked"
    if tool in READ_ONLY or (tool == "Bash" and call.partition(" ")[0] in READ_ONLY_COMMANDS):
        return "runs without asking (read-only)"
    return "runs without asking (allowed-tools)" if on(skill.get("allowed-tools", "")) else "asks you first"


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
        if not verdict.startswith("runs without asking"):
            return f"{name} did not run: {verdict}.", True
        return run_tool(name, args, files)

    answer = agent_loop(script, work, use_tool)
    if fork:
        # Step 3: The closing answer is the only thing that crosses back. The searches and file contents
        # stay in `work`, which nobody reads again.
        conversation += [{"role": "user", "content": f"/impact {argument}"}, {"role": "user", "content": answer}]
    return work, decisions


def size(messages: list) -> int:
    """Characters a model would read: the text, each tool call's name and input, and each tool result."""
    def part(block) -> int:
        if isinstance(block, str):
            return len(block)
        if isinstance(block, dict):  # a tool result that went back to Claude
            return len(str(block["content"]))
        return len(block.name) + len(json.dumps(block.input)) if block.type == "tool_use" else len(block.text)

    return sum(part(m["content"]) if isinstance(m["content"], str) else sum(map(part, m["content"])) for m in messages)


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
    calls = [("Read", "src/lib/nights.ts"), ("Read", ".env"), ("Bash", "grep -rn moment src"),
             ("Bash", "npx vitest run src/lib/nights.test.ts"), ("Bash", "npm install"), ("Edit", "")]
    for tool, call in calls:
        line, verdict = f"[1] {tool} {call}".rstrip() + ":", permission(tool, call, skill)
        say(f"{line} {verdict}" if len(line + verdict) < 60 else f"{line}\n      {verdict}")  # the terminal is about 60 wide

    main_chat, inline_chat, files = list(EARLIER), list(EARLIER), project_files()
    work, decisions = run_skill(ARGUMENT, main_chat, SCRIPT, files)
    say(f"[2] fork starts with project memory and SKILL.md\n      {len(EARLIER)} earlier messages stay out")
    say("[2] " + "\n[2] ".join(dict.fromkeys(decisions)))
    say(f"[3] comes back in this scripted run:\n      {len(ANSWER.splitlines())} lines, {len(ANSWER)} characters")

    # Step 4: The same skill and the same scripted replies without `context: fork`. The difference in size is the
    # skill's text, the search output and the contents of the files read, all from the project; only the choice
    # of which files to open, and the answer, are scripted.
    run_skill(ARGUMENT, inline_chat, SCRIPT, files, fork=False)
    forked, inline = size(main_chat) - size(EARLIER), size(inline_chat) - size(EARLIER)
    say(f"[4] added to the main conversation in this scripted run:\n      with fork {forked} characters, without {inline}")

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
