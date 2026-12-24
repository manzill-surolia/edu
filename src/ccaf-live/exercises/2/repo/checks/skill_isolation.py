"""Run the /impact skill in a context of its own, and measure what it saves.

The skill's subagent starts fresh, and only its answer comes back.
  - permission() says which tools run, ask first, or are blocked.
  - The same skill without a fork shows the difference in size.

Run:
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
    """What happens when the skill's subagent asks for a tool.

    It is for a path in the project folder. `call` is the command or path,
    for rules like Bash(npm test *).
      1. What blocks is checked first and wins: the skill's own list,
         and the deny rules in .claude/settings.json, which no skill
         can switch off.
      2. Reading and searching then run without asking, listed or not.
      3. Only then does `allowed-tools` matter: it saves a question.
      4. Anything else asks you first (in the default permission mode).
    """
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
    # Step 2: Use context: fork for running skills in an isolated sub-agent context: project memory and the skill's text only.
    #
    #   Before Carla types /impact moment, her conversation already holds 2 messages, such as "Ben is on holiday". A forked skill runs in a fresh subagent, a helper Claude with an empty conversation of its own, that sees none of them: it starts with the project's CLAUDE.md and the text of SKILL.md, so that text must state the whole task.
    #
    #   Good practice: write a forked skill as a complete brief (what to find, where, what to reply), because its subagent never sees your conversation.
    #   Bad practice: a forked skill that says 'check the file we just discussed': the subagent has no idea which file, so it guesses or searches blindly.
    #
    #   So the fork's messages are only those two, and without a fork the task goes into the main conversation instead: run_skill(argument, conversation, script, files, fork).
    # body.replace() puts the typed argument, here moment, where SKILL.md says $ARGUMENTS.
    task = {"role": "user", "content": body.replace("$ARGUMENTS", argument)}
    # memory_at_launch("carla") gives the project's CLAUDE.md, which a fork still gets; the rules that always load would come too, left out here.
    memory = {"role": "user", "content": "\n".join(t for _, _, t in memory_at_launch("carla"))}
    # With a fork the subagent works in a new list of two messages; without one it works in the conversation itself.
    work = [memory, task] if fork else conversation
    # Without a fork the skill's text is added to your own conversation, and all its searches and reads follow it there.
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
        # Step 3: Send back only the answer, so the skill runs in isolation without polluting the main conversation context.
        #
        #   In the fork the subagent searched for moment and read three files: far more text than Carla needs to see. Only the command and its five-line answer join her conversation; the searches and file contents stay in the fork.
        #
        #   Good practice: run search-heavy work in a fork or a subagent and ask for a short reply, so only the answer enters your conversation and Claude's context stays clear.
        #   Bad practice: running a big search in the main conversation: every result and file it reads stays in context, crowds out what matters and brings compaction sooner.
        #
        #   So when the fork ends we add two messages to the main conversation, the command and the closing answer that agent_loop(script, work, use_tool) returned.
        # The fork's own messages stay in `work`, returned only so the checks can look at them; nobody sends them to Claude again.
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
        1: "Older docs: allowed-tools limits a skill. Today it only pre-approves; disallowed-tools and deny rules block.",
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

    # Step 4: Verify the skill runs in isolation: run it again without context: fork and compare the sizes.
    #
    #   To see what the fork keeps out, we run the same skill with the same scripted replies, this time without the fork. The skill's text, the search output and the file contents are real; only Claude's choices, which tool calls to make and the closing answer, are scripted.
    #
    #   Good practice: fork a skill only when its work is bulky (searches, many files read) and needs nothing from your chat; /context shows what a run adds to your conversation.
    #   Bad practice: adding context: fork to every skill: a forked skill can't see your conversation, so a quick skill that needs what you just said loses it.
    #
    #   So we run it a second time on a copy of the earlier conversation and count what each run added: run_skill(ARGUMENT, inline_chat, SCRIPT, files, fork=False).
    # fork=False puts the skill's text and every search and file it reads into inline_chat.
    run_skill(ARGUMENT, inline_chat, SCRIPT, files, fork=False)
    # size(messages) counts the characters a model would read; taking off size(EARLIER) leaves what each run added.
    forked, inline = size(main_chat) - size(EARLIER), size(inline_chat) - size(EARLIER)
    # Both numbers are from this scripted run: they show what the fork keeps out, not how real Claude would search.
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
