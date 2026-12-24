"""
D3.4 · A conversation in plan mode: Claude looks and shows a plan, and nothing changes until somebody approves it

It is the conversation of commands/run_a_command.py with one more state, `planning`, and two more tools with Claude Code's
own names. ExitPlanMode shows a plan, and Agent starts the Explore subagent. The same tools are there before and after the
approval. Only what the program does with a call changes.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from claude_code.tools import AGENT_TOOLS, TOOLS, tool
from commands.run_a_command import Conversation, user, work

AGENT = tool("Agent", "Start a subagent that searches and reads for you. You get its answer and nothing that it read. It "
                      "doesn't see this conversation, so its prompt has to say everything.",
             description="The job in three to five words", prompt="The whole job, and the form of the answer",
             subagent_type="Explore. It can read and search, and it can't change a file.")
EXIT_PLAN_MODE = tool("ExitPlanMode", "Show your plan and ask for the approval. Until then, no file can change.", plan=(
    "The plan in Markdown. First the ways to do it, each in a line that starts with `- Way A`, `- Way B` and so on, with the one "
    "you advise first. Then every file that you will change, create or delete, with its full path and one line about what "
    "happens to it. Then how you check the result. Write no code."))
PLAN_TOOLS = [*TOOLS, AGENT, EXIT_PLAN_MODE]
PLAN_MODE_IS_ON = "\n\nPlan mode is on. Look at the code first and change nothing. Then show your plan with ExitPlanMode."


@dataclass
class PlanSession(Conversation):
    """`review` stands for the person at the approval prompt. It gets a plan and returns (approved?, the answer)."""
    client: object = None
    review: Callable[[str], tuple[bool, str]] = lambda plan: (False, "No, keep planning.")
    planning: bool = True
    plans: list[str] = field(default_factory=list)
    log: Callable[[str], None] = lambda line: None

    def start(self, text: str) -> str:
        self.messages.append(user(text + PLAN_MODE_IS_ON))
        return work(self.client, self, self.messages, None, PLAN_TOOLS)

    def use(self, block, command, tools) -> tuple[str, bool]:
        given = block.input if isinstance(block.input, dict) else {}
        if block.name not in [t["name"] for t in tools]:
            return super().use(block, command, tools)  # a subagent has no ExitPlanMode and starts no other subagent
        # Step 4: In plan mode the program refuses every Edit and Write, whatever settings.json allows. So Claude can't
        # start by accident, and you can't forget to stop it. Reading and searching work. A shell command is not stopped
        # by this: it goes by the usual rules, and one that settings.json allows runs and can change a file.
        if self.planning and block.name in ("Edit", "Write"):
            self.calls.append((block.name, str(given.get("file_path")), "denied"))
            self.log(f"      refused: {block.name} {given.get('file_path')}")
            return f"Cannot write to {given.get('file_path')} while in plan mode.", True

        for name in {"ExitPlanMode": ["plan"], "Agent": ["prompt", "subagent_type"]}.get(block.name, []):
            if not isinstance(given.get(name), str) or not given[name].strip():
                return f"{block.name} needs {name}, not {given.get(name)!r}.", True
        if block.name == "ExitPlanMode":
            return self.show(given["plan"])
        return self.explore(given["prompt"], given["subagent_type"]) if block.name == "Agent" else super().use(block, command, tools)

    def show(self, plan: str) -> tuple[str, bool]:
        if not self.planning:
            return "Plan mode is over: the plan is approved. Go on with the work.", True
        self.plans.append(plan)
        approved, answer = self.review(plan)
        if approved:  # Claude goes on in the same conversation. It still knows what it read and why the plan is as it is
            self.planning, self.accept_edits = False, True
        return answer, not approved

    def explore(self, prompt: str, kind: str) -> tuple[str, bool]:
        # Step 7: The Explore subagent works in a list of messages of its own. Every file it reads goes in there, and the
        # conversation gets the answer. Plan mode decides when files change. It doesn't keep what Claude reads out of the
        # conversation, so a big search needs both: plan mode, and a subagent that does the reading.
        if kind != "Explore":
            return f"There is no subagent {kind!r} here. Use Explore.", True
        self.forks.append([user(prompt)])
        answer = work(self.client, self, self.forks[-1], None, AGENT_TOOLS["Explore"])
        return answer, answer.startswith("[stopped")
