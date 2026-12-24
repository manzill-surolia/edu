"""
D3.2 · Slash commands and skills: where they live, where they work
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A team command is a file in .claude/commands/, in git. A personal
    one is in ~/.claude/commands/, on one laptop.
  - A skill is .claude/skills/<name>/SKILL.md. Its frontmatter has
    context: fork, allowed-tools and argument-hint.
  - context: fork runs the skill in a subagent. What it reads stays
    there, and only its answer comes back.
  - A skill loads when somebody needs it. CLAUDE.md is in every session,
    so it holds standards and not jobs.
  - Your own version of a team skill gets another name and lives in
    ~/.claude/skills/.

KEY IDEAS
  - Exam answer: allowed-tools limits what a skill can use. Today it
    only saves the permission question. disallowed-tools is the lock.
  - Distractor: "tell the skill to print a short summary". Wrong: the
    files it reads are in your conversation all the same. Only the fork
    keeps them out.
  - Distractor: "describe the job in CLAUDE.md, so that everybody has
    it". Wrong: that makes no command, and every session carries it.
  - Distractor: "context: fork makes a skill safe". Wrong: it separates
    what is read. It takes no tool away.
  - Distractor: "argument-hint asks for what is missing". Wrong: it only
    shows while you type. The text has to handle a missing word.

RUN
  python -m commands.run_a_command          scripted replies, no key
  python -m commands.run_a_command --live   real Claude does both jobs,
                                            on a copy in memory
"""

from __future__ import annotations

import json
import re
import textwrap
from dataclasses import dataclass, field, replace

from claude_code.files import PROJECT, visible_text
from claude_code.session import Session
from claude_code.skills import Command, at_start, find, prompt_for, verdict
from claude_code.tools import AGENT_TOOLS, TOOLS, copy_of_the_shop, use_tool
from claude_env import MODEL

MAX_ROUNDS = 40  # safety net only: a plan and all its edits are one turn
RULES = json.loads((PROJECT / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]
SYSTEM = ("You help a developer of Quillgate Books, an online bookshop, in a terminal. Your tools work on a copy of the "
          "shop's code. Paths start from the project's folder. Answer in a few sentences, or in the form you are asked for.")


class ShellLineFailed(Exception):
    """A !`...` line of a command could not run, so Claude never gets the command's text."""


@dataclass
class Conversation:
    """One person's conversation with Claude Code. `disk` is what the laptop has, `files` a copy of the shop's code."""
    disk: dict[str, str]
    accept_edits: bool = False  # the permission mode "accept edits": no question for changes to files in the project
    files: dict[str, str] = field(default_factory=copy_of_the_shop)
    messages: list[dict] = field(default_factory=list)
    forks: list[list[dict]] = field(default_factory=list)  # the messages of each subagent
    calls: list[tuple[str, str, str]] = field(default_factory=list)  # tool, what for, what Claude Code did

    def __post_init__(self):
        self.commands = find(self.disk)
        self.instructions = "\n".join(visible_text(name, self.disk[name]) for name in Session(self.disk).names())
        self.messages.append(user("\n".join([self.instructions, "Skills you can use:", *at_start(self.commands)])))

    def shell_line(self, line: str, command: Command) -> str:
        """The output of a !`...` line. It runs before Claude reads the text, so disallowed-tools doesn't hold yet. It
        can't ask you either: when it would have to, the command stops."""
        before = replace(command, fields={**command.fields, "disallowed-tools": None})
        if (says := verdict("Bash", {"command": line}, before, accept_edits=self.accept_edits, rules=RULES)) != "runs":
            raise ShellLineFailed(f"/{command.name} stopped: {line} ({says})")
        output, failed = use_tool("Bash", {"command": line}, self.files)
        if failed:
            raise ShellLineFailed(f"/{command.name} stopped: {output}")
        return output

    def use(self, block, command: Command | None, tools: list[dict]) -> tuple[str, bool]:
        """One tool call: may it run, and what comes back?"""
        there = block.name in [t["name"] for t in tools]
        says = verdict(block.name, block.input, command, accept_edits=self.accept_edits, rules=RULES) if there else "no such tool"
        about = next((block.input[k] for k in ("command", "file_path", "pattern") if block.input.get(k)), "")
        self.calls.append((block.name, str(about), says))
        if says == "runs":
            return use_tool(block.name, block.input, self.files)
        # Nobody sits in front of this program, so the answer to a question ("asks") is no.
        return {"denied": f"Permission to use {block.name} has been denied.", "no such tool": f"No such tool available: {block.name}.",
                "asks": f"{block.name} needs a permission, and nobody has given it."}[says], True


def user(content) -> dict:
    return {"role": "user", "content": content}


def work(client, talk: Conversation, messages: list[dict], command: Command | None = None, tools: list[dict] = TOOLS) -> str:
    """One turn of Claude: it calls tools until it has an answer. Everything it does is added to `messages`."""
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=tools, messages=messages)
        if response.content and response.stop_reason in ("tool_use", "end_turn"):
            messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "tool_use":
            results = [(block.id, *talk.use(block, command, tools)) for block in response.content if block.type == "tool_use"]
            messages.append(user([{"type": "tool_result", "tool_use_id": i, "content": text, "is_error": bad} for i, text, bad in results]))
        elif response.stop_reason != "end_turn":
            return f"[stopped early: {response.stop_reason}]"
        elif answer := "".join(b.text for b in response.content if b.type == "text").strip():
            return answer
        else:  # a turn can end without a word after a tool result
            messages.append(user("Please write your answer."))
    return f"[stopped: {MAX_ROUNDS} rounds without an end]"


def type_in(client, talk: Conversation, line: str) -> str:
    """What happens when somebody types a line. Returns the answer."""
    if not line.startswith("/"):
        talk.messages.append(user(line))
        return work(client, talk, talk.messages)
    name, _, typed = line[1:].partition(" ")
    if name not in talk.commands:
        return f"Unknown command: /{name}"
    command = talk.commands[name]
    try:
        text = prompt_for(command, typed.strip(), lambda shell: talk.shell_line(shell, command))
    except ShellLineFailed as problem:
        return str(problem)

    if command.fields.get("context") != "fork":
        # Step 3: Without a fork, the command works in your own conversation. Its text goes in, and so does every file it
        # reads. All of that stays, and Claude gets it again with each message that you write later.
        talk.messages.append(user(text))
        return work(client, talk, talk.messages, command)

    # With `context: fork` a subagent does the work, in a list of messages that starts with this text and nothing else.
    # (A subagent other than Explore and Plan also gets the CLAUDE.md files.) Your conversation gets the answer.
    agent = command.fields.get("agent", "general-purpose")
    own = [user(text)] if agent in ("Explore", "Plan") else [user(talk.instructions), user(text)]
    talk.forks.append(own)
    answer = work(client, talk, own, command, AGENT_TOOLS.get(agent, TOOLS))
    talk.messages += [user(line), user(answer)]
    return answer


def size(messages: list[dict]) -> int:
    """The characters that Claude reads: texts, tool calls and tool results."""
    def of(part) -> int:
        if isinstance(part, dict):
            return len(part["content"])
        return len(json.dumps(part.input)) if part.type == "tool_use" else len(getattr(part, "text", ""))

    return sum(len(m["content"]) if isinstance(m["content"], str) else sum(map(of, m["content"])) for m in messages)


def used_by(answer: str, module: str) -> list[str]:
    """Which modules import this one, by the scan's answer. An answer in another form is an error, and so is a module that
    the scan doesn't have. Neither may look like "nobody uses it"."""
    found = re.search(r"\{.*\}", answer, re.S)
    try:
        imports = {m["name"]: [re.split(r"[/.]", name) for name in m["imports_from"]] for m in json.loads(found[0])["modules"]}
    except (TypeError, ValueError, KeyError) as problem:
        raise ValueError("the scan's answer is not in the form that the skill asks for") from problem
    if not any(name.endswith(module) for name in imports):
        raise ValueError(f"the scan's answer has no module {module}")
    return [name for name, used in imports.items() if any(module in parts for parts in used)]


def where_is(files: dict[str, str], name: str) -> list[str]:
    return [path for path, code in files.items() if re.search(rf"^class {name}\b", code, re.M)]


def main() -> None:
    from backend.store import DEVELOPERS
    from claude_code.files import home_of, in_git
    from claude_env import get_client
    from commands import old_setup
    from demo.kofis_day import IMPORTS, NEXT, SCAN, SCRIPT, TICKET
    from explain import explained

    say = explained({
        1: "The place of a command's file decides who has it. .claude/ is in git, a home folder is on one laptop.",
        2: "CLAUDE.md is in every session. Of a command, Claude gets one line at the start and the text on use.",
        3: "Without a fork, a skill works in your own conversation. Everything it reads stays there.",
        4: "allowed-tools saves the question for the tools it names. The other tools are still there.",
        5: "The hint shows while you type, and that is all. The text has to say what to do without a word.",
        6: "context: fork gives the skill messages of its own. Only the answer comes back.",
        7: "disallowed-tools takes tools away until the turn ends, whatever else is allowed.",
    })
    client = get_client(SCRIPT)
    now, person = in_git(), {who: d["name"] for who, d in DEVELOPERS.items()}
    homes = {who: home_of(who) for who in DEVELOPERS}

    def people_with(command: str, repo: dict, home: dict) -> list[str]:
        return [person[who] for who in DEVELOPERS if command in find(repo | home.get(who, {}))]

    def watch(talk: Conversation, line: str) -> None:
        since = len(talk.calls)
        answer = type_in(client, talk, line)
        changes = [call for call in talk.calls[since:] if call[0] not in ("Read", "Grep", "Glob")]
        for tool, what, says in changes:
            print(f"      {says:<8}{tool} {what}")
        if not changes:
            print(f"      nothing changed. The answer: {answer[:80]}")
        print(f"      ErrorReply is now in: {', '.join(where_is(talk.files, 'ErrorReply')) or 'no file'}")

    print("BEFORE: each command with one mistake\n")
    repo, home = old_setup.set_up(now)
    have = people_with("summarize-pr", repo, home)
    say(f"[1] /summarize-pr is in ~/.claude/commands/\n      can type it: {', '.join(have)}")
    print(f"      can't: {', '.join(p for p in person.values() if p not in have)}")
    print("A first repair: the text of all four goes into CLAUDE.md")
    repaired = old_setup.text_in_claude_md(now)
    more = len(Conversation(repaired).instructions) - len(Conversation(repo).instructions)
    say(f"[2] {more:,} characters more in every session")
    print(f"      can type /summarize-pr: {', '.join(people_with('summarize-pr', repaired, {})) or 'nobody'}")

    print("\nKofi moves ErrorReply out of src/api/middleware/")
    kofi = Conversation(repo | homes["kofi"], accept_edits=True)
    type_in(client, kofi, TICKET)
    count, chars = len(kofi.messages), size(kofi.messages)
    type_in(client, kofi, SCAN)
    say(f"[3] {SCAN}\n      his conversation: {len(kofi.messages) - count} messages more, {size(kofi.messages) - chars:,} characters")
    say("[4] /refactor-imports with allowed-tools: Edit\n      Kofi's permission mode is accept edits")
    watch(kofi, IMPORTS)

    print("\nAFTER: each command has the right place and fields\n")
    say("[1] in git, so all 6 people have them:")
    team = find(now)
    for c in team.values():
        print(f"      /{c.name:<17}{c.kind}{', only you start it' if c.is_on('disable-model-invocation') else ''}")
    print("    in one home folder:")
    for who, files in homes.items():
        for name in sorted(set(find(files)) - set(team)):
            print(f"      /{name:<17}{person[who]}")
    say(f"[2] {len(chr(10).join(at_start(team))):,} characters in every session: {len(at_start(team))} lines")
    print(f"      no line for: {', '.join('/' + c.name for c in team.values() if c.is_on('disable-model-invocation'))}")

    imports = team["refactor-imports"]
    say(f"\n[5] /refactor-imports {imports.fields['argument-hint']}")
    for typed, who in ((IMPORTS.partition(" ")[2], "Kofi types both names"), ("", "Sam types none, and nothing stops him")):
        first, _, rest = prompt_for(imports, typed, lambda line: "").partition("\n\n")
        print(f"      {who}:")
        print(textwrap.fill(first, 52, initial_indent="      | ", subsequent_indent="      | ", break_on_hyphens=False))
    print(f"      so the text goes on:\n      | {rest.partition('.')[0]}.")

    kofi = Conversation(now | homes["kofi"], accept_edits=True)
    type_in(client, kofi, TICKET)
    count, chars = len(kofi.messages), size(kofi.messages)
    answer = type_in(client, kofi, SCAN)
    say(f"\n[6] {SCAN}")
    print(f"      the subagent: {len(kofi.forks[0])} messages, {size(kofi.forks[0]):,} characters")
    print(f"      his conversation: {len(kofi.messages) - count} messages more, {size(kofi.messages) - chars:,} characters")
    try:
        print("      in it, who uses middleware:\n        " + "\n        ".join(used_by(answer, "middleware") or ["nobody"]))
    except ValueError as problem:
        print(f"      {problem}")
    say("[7] /refactor-imports with disallowed-tools: Bash ...")
    watch(kofi, IMPORTS)
    print(f"    the turn is over, and Kofi types:\n      {NEXT}")
    watch(kofi, NEXT)


if __name__ == "__main__":
    main()
