"""
Where the hooks run in our own loop: around call_tool, before and after.

The Agent SDK has this built in; hooks/sdk_desk.py hands it the same list.
  - A hook takes the event as a dict and returns one, in the SDK's shapes.
  - {} means "no opinion".
  - This runner knows the desk's two answers: a deny before the tool,
    and a new result after it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from loop.agent_loop import quiet
from tools.claim_tools import fail


@dataclass(frozen=True)
class Hook:
    event: str  # PreToolUse or PostToolUse
    matcher: str  # the tool it runs for, or several: "get_claim|get_policy"
    job: str  # in a few words, for the list
    run: Callable[[dict], dict]
    on_failure: str | None = None  # "block": if the hook crashes, the tool doesn't run. Else a crash counts as no opinion


class HookedTools:
    """call_tool with hooks around it. Claude can't see them, call them or leave them out."""

    def __init__(self, run_tool, hooks: list[Hook], log=quiet):
        self.run_tool, self.hooks, self.log = run_tool, hooks, log

    def call_tool(self, name: str, args: dict) -> dict:
        event = {"tool_name": name, "tool_input": args}
        for hook in self.matching("PreToolUse", name):
            said = self.ask(hook, event)
            # Step 6: Block policy-violating actions and redirect to alternative workflows: send the deny reason to Claude.
            #
            #   A denied call must not just vanish. If CL-311's pay_out simply failed, Claude might try again with a smaller amount, or tell the customer that it was paid. The hook's reason is all Claude learns about the rule, so it says that nothing was paid and names the allowed way: human escalation, with hand_to_person.
            #
            #   Good practice: when a hook blocks a call, return a reason that says nothing happened and names the allowed next step, because that reason is all Claude learns about the rule.
            #   Bad practice: blocking a call with no reason or a bare error: Claude may retry with a smaller amount, or tell the customer the payment went through.
            #
            #   So when a PreToolUse hook says deny, the tool is skipped and the reason goes back as the call's result, marked as an error: call_tool(name, args) of HookedTools returns fail(reason).
            # A permissionDecision of "deny" from ask(hook, event) means that the tool must not run.
            if said.get("permissionDecision") == "deny":
                self.log(f"[6] Claude gets: {said['permissionDecisionReason']}")
                # fail(message) sends the hook's permissionDecisionReason back as an error; run_tool(name, args) is never called.
                return fail(said["permissionDecisionReason"])

        result = self.run_tool(name, args)
        if result["isError"]:
            return result  # as in the SDK, where a failed call has an event of its own, PostToolUseFailure
        hooks, sent = self.matching("PostToolUse", name), result["content"]
        # Step 2: Intercept tool results for transformation before the model processes them: PostToolUse hooks first.
        #
        #   After a tool has run, its result goes to Claude, and Claude takes it as it stands. The payout register writes 12/04/2026, month first; read day first, that is 12 April, and the claim looks safe to pay, though the last payout came on 4 December, after the damage. A hook that gets the result while Claude hasn't seen it can still put it right. What the tool did can't be undone any more.
        #
        #   Good practice: fix ambiguous output of your own tools before Claude reads it, in the tool or a PostToolUse hook, because Claude reasons from a result exactly as it is given.
        #   Bad practice: passing a month-first date like 12/04/2026 on raw: Claude may read 12 April, not 4 December, and judge a claim safe to pay that isn't.
        #
        #   So every result that worked passes through the PostToolUse hooks of its tool, and what a hook returns as updatedToolOutput takes the result's place: call_tool(name, args) of HookedTools does it.
        # The log notes that our code has the result before Claude does.
        if hooks:
            self.log(f"[2] {name} {next(iter(args.values()), '')} ran, and our code has the result first")
        # ask(hook, event) gives each hook the tool's own result; its updatedToolOutput, if it returns one, replaces what is sent.
        for hook in hooks:
            sent = self.ask(hook, event | {"tool_response": result["content"]}).get("updatedToolOutput", sent)
        # Claude gets what the hooks made of the result, never the raw one they replaced.
        return {"content": sent, "isError": False}

    def matching(self, event: str, tool: str) -> list[Hook]:
        return [h for h in self.hooks if h.event == event and tool in h.matcher.split("|")]

    def ask(self, hook: Hook, event: dict) -> dict:
        """What one hook says about one call. Every hook gets the tool's own result, never another hook's."""
        try:
            return hook.run({"hook_event_name": hook.event, **event}).get("hookSpecificOutput", {})
        except Exception:  # whatever went wrong in it, the check was not made
            if hook.on_failure != "block":
                return {}
            return {"permissionDecision": "deny", "permissionDecisionReason":
                    f"The check \"{hook.job}\" failed, so {event['tool_name']} did not run. Call hand_to_person."}
