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

    def use(self, block, command, tools) -> tuple[str, bool]:
        if block.name == "StructuredOutput":
            problem = next(Draft202012Validator(self.schema).iter_errors(block.input), None) if self.schema else None
            if problem:  # Claude reads what is wrong and calls the tool again
                return f"Output does not match required schema: /{'/'.join(map(str, problem.path))}: {problem.message}", True
            self.data = block.input
            return "Structured output provided successfully", False
        text, failed = super().use(block, command, tools)
        if block.name in ("Read", "Edit", "Write") and not failed:
            # Step 3: Let CLAUDE.md and the rules load for CI-invoked Claude Code, providing project context as for a person.
            #
            #   The pipeline's claude runs in the repository, so CLAUDE.md loads from the start, and each rule joins with the first file that fits it, as on a developer's laptop. When the review reads src/api/webhooks/payment.py, all of that file's standards are in context, the testing standards and the fixtures among them; with --bare, none of them is.
            #
            #   Good practice: run Claude Code in CI from inside the repository, so CLAUDE.md and the rules load as they do for a person and the prompt never repeats a standard.
            #   Bad practice: pasting the standards into every CI prompt: the copies drift from CLAUDE.md; and a run with --bare loads none of the project's standards.
            #
            #   So the request never repeats a standard, and the run's session is the same Session as a person's: PrintSession.use(block, command, tools) opens each file that Claude reads or edits in self.context.
            # self.context.open_file(path) returns what this file brings into context: a folder's CLAUDE.md, or a rule whose paths fit.
            for event in self.context.open_file(block.input["file_path"]):
                name = event["file_path"]
                # Each one is added to the tool result as a system-reminder (context Claude Code adds, not words of the user), as visible_text(name, text) gives it: no comments, no frontmatter.
                text += f"\n<system-reminder>\nContents of {name}:\n\n{visible_text(name, self.disk[name])}</system-reminder>"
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
        else:  # with a schema too: a run in which Claude only wrote a text has no structured_output
            return {"subtype": "success", "is_error": False, "num_turns": turn, "result": said}
    return {"subtype": "error_max_turns", "is_error": True, "num_turns": limit, "errors": [f"Reached maximum number of turns ({limit})"]}
