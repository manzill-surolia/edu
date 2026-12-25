"""
`claude` as a script sees it: a command and text in, JSON and a code out.

The conversation of commands/run_a_command.py, without a person.
  - It does what the real command does, by the docs
    (https://code.claude.com/docs/en/headless)
    and by tries with Claude Code 2.1.358.
  - What it leaves out is in this folder's README.

  start(client, cmd, stdin, disk, files, last)
      one run: `disk` has the instructions, `files` the shop's code
"""

from __future__ import annotations

import itertools
import json
from dataclasses import dataclass, field

from jsonschema import Draft202012Validator

from claude_code.files import visible_text
from claude_code.session import Session
from claude_code.skills import prompt_for
from claude_code.tools import TOOLS
from claude_env import MODEL
from commands.run_a_command import SYSTEM, Conversation, user

SWITCHES = {"-p", "--print", "-c", "--continue", "--bare"}
OPTIONS = {"--output-format", "--json-schema", "--tools", "--permission-mode", "--max-turns", "--max-budget-usd", "--model",
           "--system-prompt", "--system-prompt-file", "--append-system-prompt", "--append-system-prompt-file"}
REMINDER = "You must call the StructuredOutput tool to finish. Call it now."
session_numbers = itertools.count(1)


@dataclass
class Run:
    """What a script gets. `exit_code` is None while claude is still there and waits for a person."""
    stdout: str
    exit_code: int | None
    session: PrintSession | None = None  # only the model can show it; a real run keeps it to itself
    before: list[dict] = field(default_factory=list)  # the messages of earlier runs that this run began with


def options_of(cmd: list[str]) -> dict:
    """{"prompt": ..., "-p": True, "--tools": "Read", ...} of a command."""
    given, words = {"prompt": ""}, iter(cmd[1:])
    for word in words:
        if word in SWITCHES:
            given[word] = True
        elif word in OPTIONS:
            given[word] = next(words, "")
        elif word.startswith("-"):
            raise ValueError(f"error: unknown option '{word}'")
        else:
            given["prompt"] = word
    return given


def system_prompt(given: dict, disk: dict[str, str]) -> str:
    """The system prompt of a run. --system-prompt(-file) replaces Claude Code's own, and what is appended comes after it:
    the file first, then the text, as the CLI reference says. A file is read from the project, with --bare too."""
    def read(name: str) -> str:
        if name not in disk:
            raise ValueError(f"error: no such file: {name}")
        return disk[name]

    base = given.get("--system-prompt") or (read(given["--system-prompt-file"]) if "--system-prompt-file" in given else SYSTEM)
    added = [read(given["--append-system-prompt-file"])] if "--append-system-prompt-file" in given else []
    return "\n\n".join(filter(None, [base, *added, given.get("--append-system-prompt")]))


def ends(cmd: list[str]) -> bool:
    """Whether claude ends by itself after its answer."""
    given = options_of(cmd)
    return "-p" in given or "--print" in given


class PrintSession(Conversation):
    """One session that a script started. Its messages are what a later `--continue` takes up again."""

    def __post_init__(self):
        super().__post_init__()
        self.id = f"session-{next(session_numbers)}"
        self.context = Session(self.disk)
        self.schema: dict | None = None
        self.data: dict | None = None
        self.system = SYSTEM  # recorded on the first run; a --continue keeps it

    # use(): carries out one tool call of the model.
    #   def use(...)         makes a function with this name
    #   self                 the PrintSession object it works on
    #   block                the model's call: a tool's name and its input
    #   command              the slash command that runs, or None
    #   tools                the tools that this run may use
    #   -> tuple[str, bool]  returns two values: the result's text, and
    #                        whether the call failed
    def use(self, block, command, tools) -> tuple[str, bool]:
        # If the model calls StructuredOutput, it hands in its final answer as data.
        if block.name == "StructuredOutput":
            # If the run has a schema (self.schema), we check the answer against it.
            if self.schema:
                # We make a checker for the run's schema with Draft202012Validator().
                validator = Draft202012Validator(self.schema)

                # We ask the checker for every way the answer breaks the schema with .iter_errors(block.input); it gives them one at a time.
                errors = validator.iter_errors(block.input)

                # We take the first error into problem with next(errors, None); problem is None when the answer fits.
                problem = next(errors, None)
            else:
                # If the run has no schema, there is nothing to check, so problem is None.
                problem = None

            # If it doesn't fit, we return where and what is wrong, as a failed result.
            #   problem.path        where in the answer: findings, 0, line
            #   map(str, ...)       turns each of those parts into text
            #   '/'.join(...)       puts "/" between them: "findings/0/line"
            #   problem.message     what is wrong there
            #   return "...", True  two values: the text, and True: the
            #                       call failed, so the model can try again
            if problem:
                return f"Output does not match required schema: /{'/'.join(map(str, problem.path))}: {problem.message}", True

            # It fits, so we keep the answer in self.data.
            self.data = block.input

            # We return the text of success, with False: the call did not fail.
            return "Structured output provided successfully", False

        # Every other tool runs as in a conversation.
        #   super().use(...)    the use() of Conversation, the class that
        #                       PrintSession is built on
        #   text, failed = ...  its two values get a name each: the
        #                       result's text, and whether it failed
        text, failed = super().use(block, command, tools)

        # If the tool read, edited or wrote a file and did not fail, the instruction files that load for that file are added.
        if block.name in ("Read", "Edit", "Write") and not failed:
            #   Good practice: run Claude Code in CI from inside the repository, so CLAUDE.md and the rules load as they do for a person and the prompt never repeats a standard.

            #   Bad practice: pasting the standards into every CI prompt: the copies drift from CLAUDE.md; and a run with --bare loads none of the project's standards.

            # Step 3:

            # self.context.open_file(file_path) gives one event for each CLAUDE.md or rule that loads now for that file; we go through them.
            for event in self.context.open_file(block.input["file_path"]):
                # We take the instruction file's name from the event.
                name = event["file_path"]

                # We add the instruction file to the tool result, as a system-reminder.
                #   text += f"..."     adds this text behind the result
                #   <system-reminder>  marks context that Claude Code
                #                      adds: not words of the user
                #   {name}             the file's name, such as "CLAUDE.md"
                #   self.disk[name]    the file's text
                #   visible_text(...)  that text without its comments
                #                      or its frontmatter
                text += f"\n<system-reminder>\nContents of {name}:\n\n{visible_text(name, self.disk[name])}</system-reminder>"

        # We return the tool's text, with any instruction files added, and whether it failed.
        return text, failed


def start(client, cmd: list[str], stdin: str, disk: dict[str, str], files: dict[str, str], last: PrintSession | None = None) -> Run:
    given = options_of(cmd)
    if not ends(cmd):
        return Run("", None)
    session = last if last and ("-c" in given or "--continue" in given) else None
    if session is None:  # --continue without an earlier session starts a new one, and says nothing
        session = PrintSession({} if "--bare" in given else disk, given.get("--permission-mode") == "acceptEdits", {})
        session.system = system_prompt(given, disk)
    session.files, before = dict(files), session.messages[1:]  # the first message is what every session starts with
    session.data, session.schema = None, json.loads(given["--json-schema"]) if given.get("--json-schema") else None
    result = answer(client, session, given, stdin)
    as_json = given.get("--output-format") == "json"
    stdout = json.dumps({"type": "result", **result, "session_id": session.id}) if as_json else result.get("result", "")
    return Run(stdout + "\n", int(result["is_error"]), session, before)


def answer(client, session: PrintSession, given: dict, stdin: str) -> dict:
    """The turns of one run, until Claude is ready or has none left."""
    command, prompt = None, given["prompt"]
    name, _, typed = prompt.partition(" ")
    if name[:1] == "/" and name[1:] in session.commands:  # a name that nobody knows stays a text, and the run goes on
        command = session.commands[name[1:]]
        prompt = prompt_for(command, "\n".join(filter(None, [typed, stdin])), lambda line: session.shell_line(line, command))
    else:
        prompt = "\n".join(filter(None, [prompt, stdin]))
    session.messages.append(user(prompt))

    names = given.get("--tools", ",".join(t["name"] for t in TOOLS)).replace(",", " ").split()
    tools = [t for t in TOOLS if t["name"] in names]
    if session.schema:
        tools.append({"name": "StructuredOutput", "description": "Give your final answer in this form. Call it once, at the end.",
                      "input_schema": session.schema})
    reminded, limit = False, int(given.get("--max-turns") or 100)
    for turn in range(1, limit + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=session.system, tools=tools, messages=session.messages)
        said = "".join(b.text for b in response.content if b.type == "text")
        if response.stop_reason not in ("tool_use", "end_turn"):
            return {"subtype": "success", "is_error": True, "num_turns": turn, "result": f"API Error: {response.stop_reason}"}
        if response.content:
            session.messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "tool_use":
            back = [(b.id, *session.use(b, command, tools)) for b in response.content if b.type == "tool_use"]
            session.messages.append(user([{"type": "tool_result", "tool_use_id": i, "content": text, "is_error": bad}
                                          for i, text, bad in back]))
            if session.data is not None:
                return {"subtype": "success", "is_error": False, "num_turns": turn, "result": json.dumps(session.data),
                        "structured_output": session.data}
        elif session.schema and not reminded:
            session.messages.append(user(REMINDER))
            reminded = True
        else:  # with a schema too: a run in which the model only wrote a text has no structured_output
            return {"subtype": "success", "is_error": False, "num_turns": turn, "result": said}
    return {"subtype": "error_max_turns", "is_error": True, "num_turns": limit, "errors": [f"Reached maximum number of turns ({limit})"]}
