"""3C.09 · Iterating on a Plan — Approve, Edit, Re-Plan (Claude Agent SDK)

Problem: Claude's first plan is rarely exactly right, and a yes-or-no gate
leaves two bad choices: build a plan you would change, or throw it away and
start over. The review also has to work outside the CLI, so that a person, a
policy check or a second agent can review plans.

Solution: Treat a plan as a draft for review, not a contract. The approval
gate has three answers: approve (allow ExitPlanMode as is; Claude leaves plan
mode and builds), edit (allow it with a changed plan in updated_input; Claude
builds the edited version, and the edit comes back to it in the tool result)
or re-plan (deny it with feedback; Claude stays in plan mode and revises). In
the CLI these are the approve options, Ctrl+G to edit, and "No, keep
planning". This script is the same gate written as code.

Flow:
  Review loop: Claude plans read-only -> ExitPlanMode submits the plan -> reviewer decides -> re-plan denies with feedback ↺
  Approve:     approve or edit -> allow with updated_input -> switch to acceptEdits -> Claude builds

How it works:
  - permission_mode="plan" keeps Claude read-only until a plan is approved.
  - can_use_tool receives every ExitPlanMode call. Its input carries the plan
    text and planFilePath.
  - On approval the script switches the session to acceptEdits, so the build
    runs without asking for each edit.
  - Python needs two things for can_use_tool to work: a streaming session
    (ClaudeSDKClient) and a PreToolUse hook, even an empty one, to keep the
    stream open.
The scripted reviewer asks for one revision, then approves with an edit. Pass
--interactive to review the plans yourself.

Run: pip install claude-agent-sdk, then log in to Claude Code
     (or set ANTHROPIC_API_KEY).
  python 3C.09.py [--interactive]
"""

# Standard library: asyncio for the SDK (and for input() off the event loop),
# json for the settings, tempfile and Path for a throwaway project.
import asyncio
import json
import sys  # the --interactive flag
import tempfile
from pathlib import Path

# The Claude Agent SDK: a streaming client and its options, the hook and
# permission types the gate needs, and the message types we print.
from claude_agent_sdk import (
    AssistantMessage,  # one turn of Claude's output
    ClaudeAgentOptions,  # cwd, permission mode, callbacks, tools, limits
    ClaudeSDKClient,  # a streaming session, which can_use_tool needs
    HookMatcher,  # registers the PreToolUse hook that keeps the stream open
    PermissionResultAllow,  # yes, optionally with changed input
    PermissionResultDeny,  # no, with a message Claude reads
    ResultMessage,  # the end of a turn: outcome and cost
    ToolUseBlock,  # a tool call inside a turn
)

# The task: small, and it asks Claude to plan first and then ask for approval.
TASK = ("Add an optional percent discount parameter to total() in cart.py. "
        "Plan it first, then call ExitPlanMode to ask for approval.")
# The scripted reviewer's answers, in order. Once they run out, decide()
# approves.
SCRIPTED = iter([
    ("replan", "Also reject a percent below 0 or above 100 with ValueError."),  # plan 1
    ("edit", "Add a one-line docstring to total()."),  # plan 2
])


# The approval gate. Claude Code asks can_use_tool before a tool call that
# needs permission, and ExitPlanMode is the call that carries the plan.
class Gate:
    def __init__(self, interactive: bool):
        self.interactive = interactive  # a person answers instead of the script
        self.client: ClaudeSDKClient | None = None  # set once the session opens
        self.approved = False  # True once a plan is approved or edited
        self.feedback: str | None = None  # set when the last answer was re-plan

    # Step 3: the reviewer decides. Scripted answers by default; with
    # --interactive, a person types one.
    async def decide(self, plan: str) -> tuple[str, str]:
        if not self.interactive:
            return next(SCRIPTED, ("approve", ""))  # approve once the script runs out
        # input() blocks, so it runs in a thread and the event loop stays free.
        answer = await asyncio.to_thread(
            input, "[a]pprove, [e]dit <extra step>, or [r]eplan <feedback>: ")
        verb, _, text = answer.strip().partition(" ")  # "r more tests" -> r, more tests
        verbs = {"a": "approve", "e": "edit", "r": "replan"}
        return verbs.get(verb[:1], "replan"), text  # anything unclear means re-plan

    # Answers each permission question. ExitPlanMode is the one that carries a plan.
    async def can_use_tool(self, tool, data, context):
        # Any other tool that asks: denied until a plan is approved, then allowed.
        if tool != "ExitPlanMode":
            if self.approved:
                return PermissionResultAllow(updated_input=data)  # building now
            return PermissionResultDeny(message="Still planning: no edits yet.")  # not yet
        # Step 2: ExitPlanMode's input carries the plan text; show its start.
        plan = data.get("plan", "")
        print("\n----- plan submitted for review -----")
        print("\n".join(plan.splitlines()[:12]), "\n  …")
        verb, text = await self.decide(plan)  # Step 3
        print(f"----- reviewer: {verb} {text}\n")
        # Step 4: re-plan. Deny ExitPlanMode with the feedback; Claude stays in
        # plan mode and revises (↺ back to step 1).
        if verb == "replan":
            self.feedback = text  # kept in case Claude ends its turn instead
            return PermissionResultDeny(message=f"Revise the plan: {text}")
        # Step 5: approve or edit. Either way the plan is accepted.
        self.approved, self.feedback = True, None
        if verb == "edit":  # the edited plan replaces Claude's in the tool input
            data = {**data, "plan": f"{plan}\n\n## Reviewer addition\n- {text}"}
        # Step 7: switch to acceptEdits so the build runs without asking per edit.
        # Can't await here: the CLI is waiting for this callback's answer.
        asyncio.get_running_loop().create_task(
            self.client.set_permission_mode("acceptEdits"))
        return PermissionResultAllow(updated_input=data)  # Step 6: allow, maybe edited


# An empty PreToolUse hook. It changes nothing, but in Python can_use_tool only
# works while a hook like this keeps the stream open.
async def keep_stream_open(data, tool_use_id, context):
    return {}


# Prints one turn as it streams (each tool call, with its file or pattern) and
# returns the cost from the turn's result message.
async def run_turn(client: ClaudeSDKClient) -> float:
    async for message in client.receive_response():
        if isinstance(message, AssistantMessage):
            # Steps 1 and 8: reads while planning, edits once approved.
            for block in message.content:
                if isinstance(block, ToolUseBlock) and block.name != "ExitPlanMode":
                    # Show the file or search pattern each call works on.
                    target = block.input.get("file_path") or block.input.get("pattern")
                    print(f"  {block.name} {Path(target or '').name or target}")
        elif isinstance(message, ResultMessage):
            return message.total_cost_usd or 0.0  # the turn is over
    return 0.0


# Sets up a one-file project, opens a streaming session in plan mode with the
# gate attached, and nudges Claude until a plan is approved.
async def main(interactive: bool) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()  # deleted when the demo ends
        cart = root / "cart.py"
        cart.write_text("def total(items):\n    return sum(items)\n")  # the code to change
        gate = Gate(interactive)
        options = ClaudeAgentOptions(
            cwd=str(root),  # work in the throwaway project
            permission_mode="plan",  # Step 1: read-only until a plan is approved
            can_use_tool=gate.can_use_tool,  # permission questions go to the gate
            hooks={"PreToolUse": [HookMatcher(hooks=[keep_stream_open])]},  # see above
            tools=["Read", "Glob", "Grep", "Edit", "Write", "ExitPlanMode"],
            settings=json.dumps({"plansDirectory": "./plans"}),  # keep plans here
            strict_mcp_config=True,  # no MCP servers
            max_turns=25,
            max_budget_usd=1.00,  # hard caps on turns and spend
        )
        async with ClaudeSDKClient(options=options) as client:
            gate.client = client  # the gate needs it to switch permission mode
            await client.query(TASK)  # Step 1: Claude starts planning
            cost = await run_turn(client)
            # If Claude ended its turn after a re-plan answer instead of revising,
            # send the feedback as a new prompt (at most 3 times).
            for _ in range(3):  # Claude may end its turn after a re-plan answer
                if gate.approved or not gate.feedback:
                    break  # approved, or nothing left to revise
                await client.query(f"Revise the plan: {gate.feedback} Then call "
                                   "ExitPlanMode again.")
                cost = await run_turn(client)
        print("cart.py after the build:\n" + cart.read_text())  # Step 8: the result
        print(f"Approved: {gate.approved}. Cost ${cost:.4f}")


# Pass --interactive to answer at the gate yourself.
if __name__ == "__main__":
    asyncio.run(main("--interactive" in sys.argv))
