"""
Slash commands and skills: where they live, where they work.

Runs two team jobs with today's files and with the set-up before.
  - Who has which command depends on the folder it is in.
  - A forked skill keeps what it reads out of your conversation.

Run:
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

# Names for the types below, from the inside out.
# One message: {"role": "user", "content": ...}
Message = dict

# The messages of one conversation, in order.
Messages = list[Message]

# One tool call: the tool, what it was for, and what Claude Code did.
Call = tuple[str, str, str]


class ShellLineFailed(Exception):
    """A !`...` line of a command could not run, so Claude never gets the command's text."""


@dataclass
class Conversation:
    """One person's conversation with Claude Code. `disk` is what the laptop has, `files` a copy of the shop's code."""
    disk: dict[str, str]
    accept_edits: bool = False  # the permission mode "accept edits": no question for changes to files in the project
    files: dict[str, str] = field(default_factory=copy_of_the_shop)
    messages: Messages = field(default_factory=list)
    forks: list[Messages] = field(default_factory=list)  # the messages of each subagent
    calls: list[Call] = field(default_factory=list)  # tool, what for, what Claude Code did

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
        # Nobody sits in front of this program,
        # so the answer to a question ("asks") is no.
        return {"denied": f"Permission to use {block.name} has been denied.", "no such tool": f"No such tool available: {block.name}.",
                "asks": f"{block.name} needs a permission, and nobody has given it."}[says], True


def user(content) -> dict:
    return {"role": "user", "content": content}


def work(client, talk: Conversation, messages: Messages, command: Command | None = None, tools: list[dict] = TOOLS) -> str:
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


# type_in(): handles one typed line: a plain message or a /command.
#   def type_in(...)    makes a function with this name
#   client              the connection to the model
#   talk: Conversation  input: this person's conversation and files
#   line: str           input: the typed line, "/codebase-scan src/api"
#   -> str              returns the answer, as text
def type_in(client, talk: Conversation, line: str) -> str:
    # If the line doesn't start with "/", it is a plain message: we append it to the conversation and return what work() answers.
    if not line.startswith("/"):
        # We append the line to the conversation's messages as the user's message.
        #   user(line)    the message: {"role": "user", "content": line}
        #   .append(...)  adds it at the end of talk.messages
        talk.messages.append(user(line))

        # work() lets the model call tools until it answers, and we return that answer.
        return work(client, talk, talk.messages)

    # partition(" ") cuts the line after the slash at its first space: the command's name, and what is typed after it.
    #   line[1:]         the line without its first character, the "/"
    #   .partition(" ")  gives three parts: before, the space, after
    #   name             the part before: "codebase-scan"
    #   _                the space itself, which we don't use
    #   typed            the part after: "src/api"
    name, _, typed = line[1:].partition(" ")

    # If this person has no command of that name in talk.commands, we return the message "Unknown command".
    if name not in talk.commands:
        return f"Unknown command: /{name}"

    # We take the command from talk.commands by its name.
    command = talk.commands[name]

    # prompt_for() gives the command's text with the typed words filled in, and talk.shell_line() runs each !`...` line in it.
    #   try:                  runs the next line; an error goes to except
    #   command               the command's file: its fields and its text
    #   typed.strip()         the typed words, without spaces at the ends
    #   lambda shell: ...     a small function without a name; prompt_for()
    #                         calls it with each !`...` line as shell
    #   talk.shell_line(...)  what it does: runs that line, gives its output
    try:
        text = prompt_for(command, typed.strip(), lambda shell: talk.shell_line(shell, command))

    # If a !`...` line can't run (ShellLineFailed), we return its message, and the command stops there.
    except ShellLineFailed as problem:
        return str(problem)

    # If the command's context field is not "fork", it runs in your own conversation.
    if command.fields.get("context") != "fork":
        #   Good practice: run a skill that reads little in your own conversation and fork one that reads a lot, because all it reads stays there and goes with every later message.

        #   Bad practice: running a codebase scan without context: fork: every file it read stays in your conversation, filling the context your own work needs.

        # Step 3:

        # We append the command's text to your conversation's messages, as a user message.
        #   user(text)    the message: {"role": "user", "content": text}
        #   .append(...)  adds it at the end of talk.messages
        talk.messages.append(user(text))

        # work(client, talk, messages, command) lets the model call tools until it answers; each tool result is added to the same messages.
        return work(client, talk, talk.messages, command)

    # With `context: fork` a subagent does the work, in messages of its own; we read its kind from the agent field, "general-purpose" when there is none (get).
    agent = command.fields.get("agent", "general-purpose")

    # Its messages start with this text and nothing else for Explore and Plan; any other subagent also gets the CLAUDE.md files (talk.instructions).
    #   A if ... else B    A when the test is true, B when it is not
    #   agent in (...)     the test: is the kind "Explore" or "Plan"?
    #   [user(text)]       A: a list with one message, the command's text
    #   [..., user(text)]  B: two messages, the CLAUDE.md files first
    own = [user(text)] if agent in ("Explore", "Plan") else [user(talk.instructions), user(text)]

    # We append the subagent's messages (own) to talk.forks, which keeps them apart from your conversation.
    talk.forks.append(own)

    # work() runs the subagent in its own messages, with the tools of its kind (AGENT_TOOLS: Explore and Plan get no Edit or Write).
    #   own                   its own messages, in place of talk.messages
    #   command               the skill, whose fields limit its tools
    #   AGENT_TOOLS.get(...)  the tools of this kind of subagent, or all
    #                         of TOOLS for a kind that the dict doesn't have
    answer = work(client, talk, own, command, AGENT_TOOLS.get(agent, TOOLS))

    # Your conversation gets only the line you typed and the answer.
    #   [user(line), user(answer)]  a list of two user messages
    #   talk.messages += ...        adds both at the end of your messages
    talk.messages += [user(line), user(answer)]

    # We return the subagent's answer.
    return answer


def size(messages: Messages) -> int:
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
