"""
A conversation in plan mode: Claude looks and shows a plan.
Nothing changes until somebody approves it.

The conversation of commands/run_a_command.py, with one more state.
  - `planning` is that state.
  - Two more tools, with Claude Code's own names:
    ExitPlanMode shows a plan, Agent starts the Explore subagent.
  - The same tools are there before and after the approval.
  - Only what the program does with a call changes.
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

    # We define use(): it decides what happens to one tool call of the model in plan mode, and returns the result's text and whether it failed (-> tuple[str, bool]).
    def use(self, block, command, tools) -> tuple[str, bool]:
        # We take the call's input (block.input) if it is a dict, or an empty dict, so .get() below always works.
        given = block.input if isinstance(block.input, dict) else {}

        # If the tool is not in this call's tools, Conversation.use() (super()) answers as usual, with "no such tool": a subagent has no ExitPlanMode and starts no other subagent.
        if block.name not in [t["name"] for t in tools]:
            return super().use(block, command, tools)

        #   Good practice: explore an unfamiliar change in plan mode, where the model can read and search but not edit, so its plan rests on the real code before anything changes.

        #   Bad practice: letting the model edit while it is still learning the code: here it reached for card.ts before any plan, so its edits would rest on half the picture.

        # Step 4:

        # If plan mode is on (self.planning) and the call is Edit or Write, we refuse it.
        if self.planning and block.name in ("Edit", "Write"):
            # We note the refused call in self.calls as "denied".
            self.calls.append((block.name, str(given.get("file_path")), "denied"))

            # We pass the refusal to self.log(), the function the session was given to show its progress (by default it shows nothing).
            self.log(f"      refused: {block.name} {given.get('file_path')}")

            # The model gets an error as the tool result (True), so it can go on planning.
            return f"Cannot write to {given.get('file_path')} while in plan mode.", True

        # We go through the fields this tool must have: plan for ExitPlanMode, prompt and subagent_type for Agent; any other tool needs none (get gives []).
        for name in {"ExitPlanMode": ["plan"], "Agent": ["prompt", "subagent_type"]}.get(block.name, []):
            # If a field is missing or empty, we return an error that names it (`!r` prints the value the way Python writes it).
            if not isinstance(given.get(name), str) or not given[name].strip():
                return f"{block.name} needs {name}, not {given.get(name)!r}.", True

        # ExitPlanMode shows the plan to the person: self.show(plan) gives the answer.
        if block.name == "ExitPlanMode":
            return self.show(given["plan"])

        # Agent starts the subagent with self.explore(); every other tool runs as in a conversation, with super().use() (if ... else picks one).
        return self.explore(given["prompt"], given["subagent_type"]) if block.name == "Agent" else super().use(block, command, tools)

    def show(self, plan: str) -> tuple[str, bool]:
        if not self.planning:
            return "Plan mode is over: the plan is approved. Go on with the work.", True
        self.plans.append(plan)
        approved, answer = self.review(plan)
        if approved:  # Claude goes on in the same conversation. It still knows what it read and why the plan is as it is
            self.planning, self.accept_edits = False, True
        return answer, not approved

    #   Good practice: hand big read-only searches to the Explore subagent, so the files it reads stay in its own context and only its summary joins your conversation.

    #   Bad practice: thinking plan mode keeps reading out of your context: it only stops edits, and each file the model reads in your conversation stays there for every later message.

    # We define explore(): it runs the Explore subagent with a prompt and returns its answer and whether it failed (-> tuple[str, bool]).
    def explore(self, prompt: str, kind: str) -> tuple[str, bool]:
        # Step 7:

        # If the model asks for any kind other than Explore, we return an error that says to use Explore.
        if kind != "Explore":
            return f"There is no subagent {kind!r} here. Use Explore.", True

        # The subagent's messages start with its prompt and nothing else: it doesn't see this conversation; we keep them in self.forks.
        self.forks.append([user(prompt)])

        # work(client, talk, messages, None, AGENT_TOOLS["Explore"]) runs it in those messages (self.forks[-1], the last list) with Explore's tools, which have no Edit and no Write.
        answer = work(self.client, self, self.forks[-1], None, AGENT_TOOLS["Explore"])

        # Only the answer goes back as the result of the Agent call; one that stopped early (it starts with "[stopped") is marked as an error.
        return answer, answer.startswith("[stopped")
