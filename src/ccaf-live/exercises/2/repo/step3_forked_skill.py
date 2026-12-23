"""
E2.3 · A skill that runs in its own context
Exercise 2 · Configure Claude Code for a Team Development Workflow

WHAT THE EXAM TESTS
  - .claude/skills/<name>/SKILL.md is shared with the team and becomes the command /<name>. ~/.claude/skills/ is personal.
  - `context: fork` runs it in a subagent: the search output stays there and only the answer comes back.
  - The subagent doesn't see your conversation, so SKILL.md has to state the whole task.

EXAM TRAP
  The exam says `allowed-tools` restricts a skill. In Claude Code today it PRE-APPROVES: those tools run without
  asking, and other tools still go through your normal permissions. `disallowed-tools` is what blocks.

RUN
  python step3_forked_skill.py          scripted replies on the real project files, no key needed
  python step3_forked_skill.py --live   runs /impact in real Claude Code and counts who did what
"""

from __future__ import annotations

from fnmatch import fnmatch
from pathlib import Path

from claude_env import LIVE, reply, text, tool_use
from step1_project_memory import memory_at_launch
from team import PROJECT, agent_loop, check, claude_code, read_frontmatter

SKILL = PROJECT / ".claude" / "skills" / "impact" / "SKILL.md"


def project_files(root: Path = PROJECT) -> dict[str, str]:
    """The project's code, by path: what the tools below read. package.json is part of it: it names the libraries."""
    paths = [root / "package.json", *sorted((root / "src").rglob("*.ts*"))]
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in paths}


def grep(word: str, files: dict[str, str]) -> str:
    hits = [f"{path}:{n}: {line.strip()}" for path, body in files.items() for n, line in enumerate(body.splitlines(), 1) if word in line]
    return "\n".join(hits) or "no matches"


def permission(tool: str, call: str, skill: dict) -> str:
    """What happens when the skill's subagent asks for a tool. `call` is the command or path, for rules like Bash(grep *)."""
    # Step 1: Two lists with two meanings. The block list is checked first and wins. The allow list only saves
    # a question. A tool on neither list is not blocked: your normal permission settings decide. The skill allows
    # both Grep and Bash(grep *) because Claude Code searches with one on Windows and the other on macOS and Linux.
    if tool in skill["disallowed-tools"].split():
        return "blocked"
    for rule in skill["allowed-tools"].replace(" *)", "·*)").split():
        name, _, pattern = rule.rstrip(")").partition("(")
        if name == tool and (not pattern or fnmatch(call, pattern.replace("·", " "))):
            return "runs without asking"
    return "asks you first"


def run_skill(argument: str, conversation: list, script: list, fork: bool = True) -> tuple[list, list[str]]:
    """Run the skill. Returns the messages it worked in and what each tool call was told."""
    skill, body = read_frontmatter(SKILL)
    files, decisions = project_files(), []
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
        return (grep(args["pattern"], files) if name == "Grep" else files[args["file_path"]]), False

    answer = agent_loop(script, work, use_tool)
    if fork:
        # Step 3: The closing answer is the only thing that crosses back. The searches and file contents
        # stay in `work`, which nobody reads again.
        conversation += [{"role": "user", "content": f"/impact {argument}"}, {"role": "user", "content": answer}]
    return work, decisions


# Scripted Claude: it searches, reads every hit, then tries to fix something although it was told not to.
USERS_OF_MOMENT = ["src/api/bookings.ts", "src/lib/nights.ts", "src/ui/BookingForm.tsx"]
ANSWER = ("package.json: lists moment as a dependency\nsrc/api/bookings.ts: refuses arrival dates in the past\n"
          "src/lib/nights.ts: counts nights, so it sets the price\nsrc/ui/BookingForm.tsx: formats both dates\n"
          "Riskiest: nights.ts, because every price depends on it.")
SCRIPT = [reply("tool_use", tool_use("g1", "Grep", {"pattern": "moment"})),
          reply("tool_use", *[tool_use(f"r{i}", "Read", {"file_path": f}) for i, f in enumerate(USERS_OF_MOMENT)]),
          reply("tool_use", tool_use("e1", "Edit", {"file_path": "src/lib/nights.ts", "old_string": " + 1", "new_string": ""})),
          reply("end_turn", text(ANSWER))]


def size(messages: list) -> int:
    return sum(len(str(m["content"])) for m in messages)


def main() -> None:
    skill, _ = read_frontmatter(SKILL)
    for tool, call in [("Read", ""), ("Bash", "grep -rn moment src"), ("Bash", "npm install"), ("Edit", "")]:
        print(f"[1] {tool} {call}".rstrip() + f": {permission(tool, call, skill)}")

    earlier = [{"role": "user", "content": "Ben is on holiday, so we ship PW-31 first."},
               {"role": "assistant", "content": [text("Noted: PW-31 first.")]}]
    main_chat, inline_chat = list(earlier), list(earlier)
    before = project_files()
    work, decisions = run_skill("moment", main_chat, SCRIPT)
    print(f"[2] fork starts with project memory and SKILL.md\n      {len(earlier)} earlier messages stay out")
    print("[2] " + "\n[2] ".join(dict.fromkeys(decisions)))
    print(f"[3] comes back: {len(ANSWER.splitlines())} lines, {len(ANSWER)} characters")

    # Step 4: The same skill and the same scripted replies without `context: fork`. The difference in size is
    # real file content from the project; only the choice of which files to open is scripted.
    run_skill("moment", inline_chat, SCRIPT, fork=False)
    forked, inline = size(main_chat) - size(earlier), size(inline_chat) - size(earlier)
    print(f"[4] added to the main conversation:\n      with fork {forked} characters, without {inline}")

    check("the skill is in the project, so the team shares it", SKILL.is_file() and skill["context"] == "fork")
    check("the fork never saw the earlier conversation", "Ben is on holiday" not in str(work))
    check("the main conversation got only the command and answer", len(main_chat) == len(earlier) + 2)
    check("no file content reached the main conversation", "import moment" not in str(main_chat) and "import moment" in str(inline_chat))
    check("the edit was blocked and no file changed", "Edit: blocked" in decisions and project_files() == before)


async def live() -> None:
    """Real Claude Code. Tool calls made inside the fork carry the id of the call that started it."""
    s = await claude_code("/impact moment", strict_mcp_config=True)
    inside = [name for name, _, by_subagent in s.calls if by_subagent]
    outside = [name for name, _, by_subagent in s.calls if not by_subagent]
    print(f"\nlive: {len(inside)} tool calls in the fork ({', '.join(inside)}), {len(outside)} in the main conversation")
    print(s.result.result or f"[no answer: {s.result.subtype}]")
    check("Claude Code found the skill", "impact" in s.start.get("skills", []))
    check("the searching happened in the fork", bool(inside) and not outside)
    check("the skill changed no file", project_files(s.project) == project_files())


if __name__ == "__main__":
    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
