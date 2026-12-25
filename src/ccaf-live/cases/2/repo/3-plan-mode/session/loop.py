"""
One conversation with Claude in a permission mode, as Claude Code runs it.

Both modes run the same loop, tools and prompt.
  - The mode is a value in our code, not in the prompt.
  - It decides whether a Write goes through,
    so Claude can't talk its way around it.
"""

from __future__ import annotations

from collections.abc import Callable

from checks.plan_check import short
from claude_env import MODEL
from session.tools import TOOLS, run_tool

MAX_ROUNDS = 40  # safety net only: a real migration phase reads and writes a lot
CHANGES = {"Write"}  # the tools that change a file


class Session:
    """`review` is asked about every plan, like the approval prompt in Claude Code: it returns (approved?, answer)."""

    def __init__(self, client, system: str, shop: dict[str, str], mode: str, review: Callable | None = None, log=lambda line: None):
        self.client, self.system, self.shop, self.mode, self.review, self.log = client, system, shop, mode, review, log
        self.messages: list[dict] = []
        self.blocked: list[str] = []  # writes that the mode stopped
        self.plan: dict | None = None  # the approved plan

    #   Good practice: explore a large change in plan mode first: Claude Code blocks file edits there, so the model can read and search freely without touching the code.

    #   Bad practice: writing 'don't change anything yet' in the prompt instead: that is a request the model can lose track of, while plan mode actually stops the edit.

    # use(): runs one tool call of the model, and says what goes back to the model and whether that is an error.
    #   def use(...)         makes a method with this name; send() runs it
    #                        for every tool call of a reply
    #   self                 the Session it works in
    #   block                input: the model's tool call: its name,
    #                        "Write", and its input,
    #                        {"file_path": "src/api/users.js", ...}
    #   mode: str            input: the mode the model's message started in,
    #                        "plan" or "acceptEdits"
    #   -> tuple[str, bool]  returns what goes back and whether it is an
    #                        error: ("Not written: ...", True)
    def use(self, block, mode: str) -> tuple[str, bool]:
        # Step 3:

        # In plan mode, a tool that changes a file (a name in CHANGES, here Write) is stopped before it runs: the mode decides, not the prompt.
        if mode == "plan" and block.name in CHANGES:
            # We take the call's input (`or {}` stands in when the call has no input).
            call_input = block.input or {}

            # We read the file it wanted to write; .get gives None when the input has no file_path.
            file_path = call_input.get("file_path")

            # We keep the path, as text (str), in self.blocked.
            self.blocked.append(str(file_path))

            # The model gets an error (True) that says what to do instead: show the plan with present_plan.
            return "Not written: this session is in plan mode. Look at the code, then show your plan with present_plan.", True

        # Any other tool than present_plan runs as it is: run_tool() works on the shop's files and returns its result.
        if block.name != "present_plan":
            return run_tool(self.shop, block.name, block.input)

        # A plan outside plan mode, after a plan is approved already, or with no one to review it, gets an error back.
        if mode != "plan" or self.plan or self.review is None:
            return "There is no plan to approve now. Do the work you were asked for.", True

        # self.review(block.input) shows the plan to the reviewer, who returns two values; we fill two names with them.
        #   approved  True when the reviewer approves the plan
        #   answer    the reviewer's words, which go back to the model
        approved, answer = self.review(block.input)

        # A plan that is not approved goes back with the reviewer's answer as an error, and the mode stays plan.
        if not approved:
            return answer, True

        #   Good practice: carry out an approved plan in the same session, switching to auto-accept edits, so the model keeps everything it read while planning.

        #   Bad practice: starting a fresh session to implement the plan: the model no longer has the files it read or the reasons behind the plan, and must read it all again.

        # Step 7:

        # We keep the approved plan in self.plan.
        self.plan = block.input

        # We switch the same session to "acceptEdits", so the next Write goes through and the model keeps all it read.
        self.mode = "acceptEdits"

        # We return the reviewer's answer, the order to start phase 1, as a result that is no error (False).
        return answer, False

    def send(self, text: str) -> str:
        """Send a message and let Claude work until it ends its turn. Returns "done", or why it stopped early."""
        self.messages.append({"role": "user", "content": text})
        for _ in range(MAX_ROUNDS):
            response = self.client.messages.create(model=MODEL, max_tokens=16000, system=self.system, tools=TOOLS, messages=self.messages)
            self.messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason != "tool_use":
                return "done" if response.stop_reason == "end_turn" else f"stopped: {response.stop_reason}"
            mode, results, seen = self.mode, [], {}
            for block in (b for b in response.content if b.type == "tool_use"):
                content, wrong = self.use(block, mode)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": wrong})
                if block.name != "present_plan":  # there the review speaks
                    end = "ok" if not wrong else "BLOCKED" if mode == "plan" and block.name in CHANGES else "error"
                    seen.setdefault((block.name, end), []).append(str(next(iter((block.input or {}).values()), "")))
            for (name, end), targets in seen.items():
                self.log(f"{'[3]' if mode == 'plan' else '[7]'} mode {mode}: {name} {short(targets)}: {end}")
            self.messages.append({"role": "user", "content": results})
        return "stopped: too many rounds"
