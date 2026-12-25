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

# Names for the types below, from the inside out.
# What the person says to a plan: (approved?, the answer)
Approval = tuple[bool, str]

# A function that gets a plan's text and gives back an Approval.
Reviewer = Callable[[str], Approval]


@dataclass
class PlanSession(Conversation):
    """`review` stands for the person at the approval prompt. It gets a plan and returns (approved?, the answer)."""
    client: object = None
    review: Reviewer = lambda plan: (False, "No, keep planning.")
    planning: bool = True
    plans: list[str] = field(default_factory=list)
    log: Callable[[str], None] = lambda line: None

    def start(self, text: str) -> str:
        self.messages.append(user(text + PLAN_MODE_IS_ON))
        return work(self.client, self, self.messages, None, PLAN_TOOLS)

    # use(): decides what happens to one tool call of the model.
    #   def use(...)         makes a function with this name
    #   self                 the PlanSession object it works on
    #   block                the model's tool call: a tool's name and input
    #   command              the slash command that is running, or None
    #   tools                the tools the model has in this turn
    #   -> tuple[str, bool]  returns two things: the result's text, and
    #                        True when the result is an error
    def use(self, block, command, tools) -> tuple[str, bool]:
        # We take the call's input, in a form that .get() below can always read: if block.input really is a dict (isinstance), such as {"file_path": ...}, we keep it as given.
        if isinstance(block.input, dict):
            given = block.input
        else:
            # If not, the model sent something else, and we take an empty dict, so that given.get() still works.
            given = {}

        # A tool that is not among this turn's tools gets the usual "no such tool": the subagent has no ExitPlanMode and no Agent.
        #   [t["name"] for ...]      the names of the tools: "Read", "Grep"
        #   block.name not in [...]  true when the tool isn't among them
        #   super().use(...)         Conversation's use(); its answer is
        #                            "No such tool available: ExitPlanMode."
        if block.name not in [t["name"] for t in tools]:
            return super().use(block, command, tools)

        #   Good practice: explore an unfamiliar change in plan mode, where the model can read and search but not edit, so its plan rests on the real code before anything changes.

        #   Bad practice: letting the model edit while it is still learning the code: here it reached for card.ts before any plan, so its edits would rest on half the picture.

        # Step 4:

        # If plan mode is on (self.planning) and the call is Edit or Write, we refuse it.
        if self.planning and block.name in ("Edit", "Write"):
            # We take the path of the file the model wanted to change with given.get(); it is None when the input has no "file_path".
            wanted_file = given.get("file_path")

            # We turn the path into a text with str(); a missing path becomes the text "None".
            wanted_file_as_text = str(wanted_file)

            # We note the refused call in self.calls as "denied".
            #   (..., ..., "denied")  one entry: tool, file, what happened
            #   .append(...)          adds the entry at the list's end
            self.calls.append((block.name, wanted_file_as_text, "denied"))

            # We pass the refusal to self.log(), the function the session was given to show its progress (by default it shows nothing).
            self.log(f"      refused: {block.name} {given.get('file_path')}")

            # The model gets an error as the tool result, so it can go on planning.
            #   return A, True  gives back two things: the text, and True
            #                   for "this is an error"
            #   f"Cannot ..."   the text, with the file's path filled in
            return f"Cannot write to {given.get('file_path')} while in plan mode.", True

        # We go through the fields that this tool must have.
        #   {"ExitPlanMode": [...], ...}  a dict: a tool -> its fields
        #   ["plan"]                      ExitPlanMode needs a plan
        #   ["prompt", "subagent_type"]   Agent needs a job and a kind
        #   .get(block.name, [])          its list; [] for any other tool
        #   for name in ...               takes one field's name at a time
        for name in {"ExitPlanMode": ["plan"], "Agent": ["prompt", "subagent_type"]}.get(block.name, []):
            # If a field is missing or empty, we return an error that names it.
            #   not isinstance(..., str)  true when the field isn't a text
            #   not given[name].strip()   true when it holds only spaces
            #   {given.get(name)!r}       as Python writes it: None or ''
            #   return ..., True          the text, and True for "an error"
            if not isinstance(given.get(name), str) or not given[name].strip():
                return f"{block.name} needs {name}, not {given.get(name)!r}.", True

        # ExitPlanMode shows the plan to the person: self.show(plan) gives the answer.
        if block.name == "ExitPlanMode":
            return self.show(given["plan"])

        # The tool Agent starts the subagent: we return what self.explore() gives back for the prompt (Step 7).
        #   given["subagent_type"]  the kind the model asked for: "Explore"
        if block.name == "Agent":
            return self.explore(given["prompt"], given["subagent_type"])

        # Every other tool runs as in any conversation: we return what Conversation's use() (super().use) gives back, as for Read or Grep.
        return super().use(block, command, tools)

    def show(self, plan: str) -> tuple[str, bool]:
        if not self.planning:
            return "Plan mode is over: the plan is approved. Go on with the work.", True
        self.plans.append(plan)
        approved, answer = self.review(plan)
        if approved:  # The model goes on in the same conversation. It still knows what it read and why the plan is as it is
            self.planning, self.accept_edits = False, True
        return answer, not approved

    #   Good practice: hand big read-only searches to the Explore subagent, so the files it reads stay in its own context and only its summary joins your conversation.

    #   Bad practice: thinking plan mode keeps reading out of your context: it only stops edits, and each file the model reads in your conversation stays there for every later message.

    # explore(): runs the Explore subagent and gives back only its answer.
    #   def explore(...)     makes a function with this name
    #   self                 the PlanSession object it works on
    #   prompt: str          input: the whole job, as the model wrote it
    #   kind: str            input: the kind of subagent: "Explore"
    #   -> tuple[str, bool]  returns two things: the answer or an error's
    #                        text, and True for an error or an early stop
    def explore(self, prompt: str, kind: str) -> tuple[str, bool]:
        # Step 7:

        # If the model asks for any kind other than Explore, we return an error that says to use Explore.
        #   {kind!r}          the kind as Python writes it, quoted: 'Plan'
        #   return ..., True  the text, and True for "an error"
        if kind != "Explore":
            return f"There is no subagent {kind!r} here. Use Explore.", True

        # The subagent's messages start with its prompt and nothing else: it doesn't see this conversation.
        #   user(prompt)            the prompt as a user message
        #   [...]                   a new list with that one message in it
        #   self.forks.append(...)  keeps the list, apart from self.messages
        self.forks.append([user(prompt)])

        # work() runs the subagent in its own messages until it has an answer.
        #   self.client             the connection to the model
        #   self                    the session; its use() decides each call
        #   self.forks[-1]          the last list: the one just added
        #   None                    no slash command is running
        #   AGENT_TOOLS["Explore"]  Explore's tools: no Edit and no Write
        answer = work(self.client, self, self.forks[-1], None, AGENT_TOOLS["Explore"])

        # Only the answer goes back, as the result of the Agent call.
        #   return A, B                    gives back two things at once
        #   answer                         its last text, not what it read
        #   answer.startswith("[stopped")  True when it stopped early: then
        #                                  the result counts as an error
        return answer, answer.startswith("[stopped")
