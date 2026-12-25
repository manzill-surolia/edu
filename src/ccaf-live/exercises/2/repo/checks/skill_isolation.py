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

# What each tool call of a skill was told: ["Grep: runs without asking (read-only)"].
Decisions = list[str]

# One run of a skill: the messages it worked in, then its Decisions.
SkillRun = tuple[list, Decisions]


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


# run_skill(): runs the /impact skill on an argument, with a fork or
# without, and gives back the messages it worked in and what each tool
# call was told.
#   def run_skill(...)     makes a function with this name; main()
#                          runs it twice, with a fork and without
#   argument: str          input: what is typed after /impact, "moment"
#   conversation: list     input: your conversation so far; the run
#                          adds to it
#   script: list           input: the scripted replies of the subagent
#   files: dict[str, str]  input: a copy of the project's files in
#                          memory, path -> text
#   fork: bool = True      input: run in a fork; True when left out
#   -> SkillRun            returns the messages and the decisions:
#                          ([memory, task, ...], ["Grep: runs ..."])
def run_skill(argument: str, conversation: list, script: list, files: dict[str, str], fork: bool = True) -> SkillRun:
    # read_frontmatter(SKILL) splits SKILL.md into its settings (skill) and its text (body).
    skill, body = read_frontmatter(SKILL)

    # decisions starts empty and collects what each tool call was told.
    decisions = []

    #   Good practice: write a forked skill as a complete brief (what to find, where, what to reply), because its subagent never sees your conversation.

    #   Bad practice: a forked skill that says 'check the file we just discussed': the subagent has no idea which file, so it guesses or searches blindly.

    # Step 2:

    # The skill's text becomes the task message, with $ARGUMENTS replaced by what was typed after /impact (argument).
    task = {"role": "user", "content": body.replace("$ARGUMENTS", argument)}

    # memory_at_launch("carla") gives the CLAUDE.md files loaded at launch: the project's one, which a fork still gets; the rules that always load would come too, left out here.
    launch_files = memory_at_launch("carla")

    # memory_texts starts empty; it will hold the text of each of those files.
    memory_texts = []

    # We go through the files; each is a level, a path and a text, and we need only the text.
    for _, _, text in launch_files:
        # We add the file's text to memory_texts.
        memory_texts.append(text)

    # We join the texts into one message, one under another ("\n".join).
    memory = {"role": "user", "content": "\n".join(memory_texts)}

    # With a fork the subagent works in a new list of two messages, memory and task.
    if fork:
        work = [memory, task]
    else:
        # Without one it works in the conversation itself.
        work = conversation

    # Without a fork we append the skill's text to your own conversation, and all its searches and reads follow it there.
    if not fork:
        conversation.append(task)

    # use_tool(): handles each tool call the subagent makes.
    #   def use_tool(...)    makes a function with this name; agent_loop()
    #                        calls it for each tool call
    #   name: str            input: the tool's name, "Grep"
    #   args: dict           input: the call's input,
    #                        {"file_path": "src/lib/nights.ts"}
    #   -> tuple[str, bool]  returns the tool's text and True when it
    #                        went wrong
    def use_tool(name: str, args: dict) -> tuple[str, bool]:
        # args.get("file_path", "") gives the call's file, or "" when the call has none.
        file_path = args.get("file_path", "")

        # permission() says what happens to this call.
        verdict = permission(name, file_path, skill)

        # We record the tool's name and its verdict in decisions.
        decisions.append(f"{name}: {verdict}")

        # If the verdict does not start with "runs without asking", the tool does not run: we return why, with True for went wrong.
        #   f"{name} did not run: ..."  why, as text: "Edit did not run:
        #                               blocked."
        #   , True                      the second value: it went wrong
        if not verdict.startswith("runs without asking"):
            return f"{name} did not run: {verdict}.", True

        # Otherwise run_tool(name, args, files) runs it on the copy of the files in memory.
        return run_tool(name, args, files)

    # agent_loop(script, work, use_tool) plays the scripted replies back in work, sends each tool call to use_tool, and returns the closing answer.
    answer = agent_loop(script, work, use_tool)

    # With a fork, only the command and the answer go back to your conversation.
    if fork:
        #   Good practice: run search-heavy work in a fork or a subagent and ask for a short reply, so only the answer enters your conversation and the model's context stays clear.

        #   Bad practice: running a big search in the main conversation: every result and file it reads stays in context, crowds out what matters and brings compaction sooner.

        # Step 3:

        # We add two messages to your conversation with +=: the command you typed (/impact and the argument) and the subagent's answer; nothing it read comes along.
        #   f"/impact {argument}"  the command: "/impact moment"
        #   answer                 the subagent's closing answer
        conversation += [{"role": "user", "content": f"/impact {argument}"}, {"role": "user", "content": answer}]

    # We return the messages the skill worked in, and the decisions.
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


# main(): runs the scripted check of the /impact skill, prints each step
# with its note, then the PASS or FAIL lines.
#   def main()  makes a function with this name; it runs when the file
#               is run: python -m checks.skill_isolation
#   -> None     returns nothing: it prints
def main() -> None:
    # We import the scripted replies and texts from demo.impact_replies; only main() needs them.
    from demo.impact_replies import ANSWER, ARGUMENT, EARLIER, SCRIPT

    # We import explained(), which makes a print() that puts each step's note above its first line.
    from explain import explained

    # say() prints like print(), with the note for each step number above that step's first printed line.
    say = explained({
        1: "Older docs: allowed-tools limits a skill. Today it only pre-approves; disallowed-tools and deny rules block.",
        2: "context: fork runs the skill in a subagent. It can't see what you said before, so SKILL.md states the whole task.",
        3: "Only the closing answer reaches you. Everything the subagent searched and read stays behind in the fork.",
        4: "Run the same skill without the fork to compare: now everything it reads lands in the main conversation.",
    })

    # read_frontmatter(SKILL) gives the skill's settings, such as context and allowed-tools; we drop its text (_).
    skill, _ = read_frontmatter(SKILL)

    # We list the tool calls to ask about: each tool with its path or command, from reading a file to an Edit.
    calls = [("Read", "src/lib/nights.ts"), ("Read", ".env"), ("Bash", "grep -rn moment src"),
             ("Bash", "npx vitest run src/lib/nights.test.ts"), ("Bash", "npm install"), ("Edit", "")]

    # We ask permission() about each call in turn.
    for tool, call in calls:
        # We write the start of the line, such as "[1] Read src/lib/nights.ts:"; rstrip() takes off the space left when call is "".
        line = f"[1] {tool} {call}".rstrip() + ":"

        # We ask permission(tool, call, skill) for its verdict.
        verdict = permission(tool, call, skill)

        # If line and verdict fit in under 60 characters (the terminal is about 60 wide), they go on one line.
        if len(line + verdict) < 60:
            shown = f"{line} {verdict}"
        else:
            # If not, the verdict goes on the next line.
            shown = f"{line}\n      {verdict}"

        # We print it with say().
        say(shown)

    # We make a copy of the earlier conversation with list(), for the run with a fork.
    main_chat = list(EARLIER)

    # We make a second copy, for the run without a fork.
    inline_chat = list(EARLIER)

    # project_files() reads the app's files into memory.
    files = project_files()

    # run_skill() runs /impact in a fork, adding to main_chat, and gives back the fork's messages and its decisions.
    work, decisions = run_skill(ARGUMENT, main_chat, SCRIPT, files)

    # We print that the fork starts with the project memory and SKILL.md, and how many earlier messages stay out.
    say(f"[2] fork starts with project memory and SKILL.md\n      {len(EARLIER)} earlier messages stay out")

    # dict.fromkeys() makes a dict of the decisions, which drops repeats and keeps the order.
    different = dict.fromkeys(decisions)

    # We join them, so each goes on a line of its own after "[2] ".
    joined = "\n[2] ".join(different)

    # We print each different decision once, one per line.
    say("[2] " + joined)

    # splitlines() cuts the answer that comes back into its lines.
    answer_lines = ANSWER.splitlines()

    # We count them with len().
    answer_line_count = len(answer_lines)

    # We print how many lines and characters the answer has.
    say(f"[3] comes back in this scripted run:\n      {answer_line_count} lines, {len(ANSWER)} characters")

    #   Good practice: fork a skill only when its work is bulky (searches, many files read) and needs nothing from your chat; /context shows what a run adds to your conversation.

    #   Bad practice: adding context: fork to every skill: a forked skill can't see your conversation, so a quick skill that needs what you just said loses it.

    # Step 4:

    # run_skill(..., fork=False) runs the same skill again without a fork, in inline_chat.
    run_skill(ARGUMENT, inline_chat, SCRIPT, files, fork=False)

    # size(messages) counts the characters a model would read; taking off size(EARLIER) leaves what the run with a fork added.
    forked = size(main_chat) - size(EARLIER)

    # The same for the run without a fork.
    inline = size(inline_chat) - size(EARLIER)

    # We print both numbers; they are from this scripted run: they show what the fork keeps out, not how a real session would search.
    say(f"[4] added to the main conversation in this scripted run:\n      with fork {forked} characters, without {inline}")

    # check() prints PASS or FAIL: SKILL.md is in the project and its context is "fork".
    #   SKILL.is_file()          True when SKILL.md is there
    #   and                      both sides must be true
    #   skill["context"] == ...  True when its context is "fork"
    check("the skill is in the project, so the team shares it", SKILL.is_file() and skill["context"] == "fork")

    # We check that the earlier conversation's "Ben is on holiday" is nowhere in the fork's messages (work).
    check("the fork never saw the earlier conversation", "Ben is on holiday" not in str(work))

    # We check that the main conversation grew by two messages only: the command and the answer.
    check("the main conversation got only the command and answer", len(main_chat) == len(EARLIER) + 2)

    # We check that the file text "import moment" reached the conversation of the run without a fork, but not the main one.
    #   str(main_chat)    the conversation with a fork, as one text
    #   and               both sides must be true
    #   str(inline_chat)  the conversation without a fork, as one text
    check("no file content reached the main conversation", "import moment" not in str(main_chat) and "import moment" in str(inline_chat))

    # We check that the Edit was blocked and that the copy of the files still equals what project_files() reads.
    #   "Edit: blocked" in decisions  True when that decision is there
    #   and                           both sides must be true
    #   files == project_files()      True when the copy equals the files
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
