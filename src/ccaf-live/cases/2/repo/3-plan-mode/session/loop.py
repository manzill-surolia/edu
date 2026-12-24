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

    def use(self, block, mode: str) -> tuple[str, bool]:
        """One tool call: (what goes back to Claude, is it an error?). `mode` is the one Claude's message started in."""
        # Step 3: Let the investigation phase run: plan mode explores the codebase safely, so every file change is blocked.
        #
        #   In plan mode Claude may Glob, Grep and Read the shop, but if it tries to Write users.js, the call is stopped before it runs, whatever reason Claude gives.
        #
        #   Good practice: explore a large change in plan mode first: Claude Code blocks file edits there, so Claude can read and search freely without touching the code.
        #   Bad practice: writing 'don't change anything yet' in the prompt instead: that is a request Claude can lose track of, while plan mode actually stops the edit.
        #
        #   The mode is a value in our code, not a line in the prompt, so Claude can't talk its way around it: Session.use(block, mode) checks it on every tool call.
        # A call to a tool in CHANGES, here Write, while the mode is plan never runs.
        if mode == "plan" and block.name in CHANGES:
            # Its file_path is kept in self.blocked, and Claude gets an error that says what to do instead: show the plan with present_plan.
            self.blocked.append(str((block.input or {}).get("file_path")))
            return "Not written: this session is in plan mode. Look at the code, then show your plan with present_plan.", True

        if block.name != "present_plan":
            return run_tool(self.shop, block.name, block.input)
        if mode != "plan" or self.plan or self.review is None:
            return "There is no plan to approve now. Do the work you were asked for.", True
        approved, answer = self.review(block.input)
        if not approved:
            return answer, True
        # Step 7: Switch to direct execution for implementation: approving the plan changes the mode, and nothing else.
        #
        #   Once the developer approves a plan, Claude may write files without a question for each, and it goes on in the same conversation, so it still knows the code it read while planning.
        #
        #   Good practice: carry out an approved plan in the same session, switching to auto-accept edits, so Claude keeps everything it read while planning.
        #   Bad practice: starting a fresh session to implement the plan: Claude no longer has the files it read or the reasons behind the plan, and must read it all again.
        #
        #   So approval keeps the messages and changes one value: Session.use(block, mode) stores the plan and sets self.mode to acceptEdits.
        # The approved plan is kept for the check after phase 1, and the next round of Session.send(text) runs in acceptEdits.
        self.plan, self.mode = block.input, "acceptEdits"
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
