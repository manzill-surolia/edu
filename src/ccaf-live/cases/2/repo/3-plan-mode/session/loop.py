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
        # Step 3: Block every file change while in plan mode.
        #   Why: Claude may read and search, but a plan must never cost a file.
        #   - The Write is stopped before it runs, whatever reason Claude gives.
        #   - Claude is told what to do instead: show the plan.
        if mode == "plan" and block.name in CHANGES:
            self.blocked.append(str((block.input or {}).get("file_path")))
            return "Not written: this session is in plan mode. Look at the code, then show your plan with present_plan.", True

        if block.name != "present_plan":
            return run_tool(self.shop, block.name, block.input)
        if mode != "plan" or self.plan or self.review is None:
            return "There is no plan to approve now. Do the work you were asked for.", True
        approved, answer = self.review(block.input)
        if not approved:
            return answer, True
        # Step 7: Approve the plan by changing the mode, and nothing else.
        #   Why: the same conversation goes on, so Claude keeps what it learned.
        #   - The mode becomes acceptEdits; nothing else is reset.
        #   - From here on, edits go through without a question for each.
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
