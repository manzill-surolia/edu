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

    # call_tool(): runs one tool, with its hooks before and after it.
    #   def call_tool(...)  makes a function with this name
    #   self                the HookedTools object: the tools and the hooks
    #   name: str           input: the tool's name, "pay_out"
    #   args: dict          input: its input, {"claim_id": "CL-311", ...}
    #   -> dict             returns the tool result that the model gets
    def call_tool(self, name: str, args: dict) -> dict:
        # We describe the call as an event: the tool's name and its input.
        event = {"tool_name": name, "tool_input": args}

        # We go through every PreToolUse hook whose matcher names this tool, found with matching().
        for hook in self.matching("PreToolUse", name):
            # We ask the hook what it says about the call with ask(hook, event).
            said = self.ask(hook, event)

            #   Good practice: when a hook blocks a call, return a reason that says nothing happened and names the allowed next step, because that reason is all the model learns about the rule.

            #   Bad practice: blocking a call with no reason or a bare error: the model may retry with a smaller amount, or tell the customer the payment went through.

            # Step 6:

            # If the hook denies the call, we log its reason and send it back as an error.
            if said.get("permissionDecision") == "deny":
                # We log the reason the model gets.
                self.log(f"[6] Claude gets: {said['permissionDecisionReason']}")

                # We return fail(message) with the hook's permissionDecisionReason; run_tool(name, args) is never called.
                return fail(said["permissionDecisionReason"])

        # No hook denied it, so we run the tool with self.run_tool(name, args).
        result = self.run_tool(name, args)

        # If the tool failed, we return its error as it is, with no PostToolUse hook: in the SDK a failed call has an event of its own (PostToolUseFailure).
        if result["isError"]:
            return result

        # We find this tool's PostToolUse hooks, and what is sent so far.
        #   hooks, sent = A, B  fills two names at once, in this order
        #   self.matching(...)  the PostToolUse hooks whose matcher names
        #                       this tool
        #   result["content"]   the tool's own answer: it is what is sent
        #                       when no hook changes it
        hooks, sent = self.matching("PostToolUse", name), result["content"]

        #   Good practice: fix ambiguous output of your own tools before the model reads it, in the tool or a PostToolUse hook, because the model reasons from a result exactly as it is given.

        #   Bad practice: passing a month-first date like 12/04/2026 on raw: the model may read 12 April, not 4 December, and judge a claim safe to pay that isn't.

        # Step 2:

        # If this tool has hooks, we log that our code has the result first.
        #   if hooks       true when the list has any hook in it
        #   f"..."         a text; each { } is filled with a value
        #   args.values()  the values of the tool's input, without the keys
        #   iter(...)      lets us take them one at a time
        #   next(..., '')  takes the first one, "CL-310"; '' if none
        if hooks:
            self.log(f"[2] {name} {next(iter(args.values()), '')} ran, and our code has the result first")

        # Each hook gets the tool's own result, and may replace what is sent.
        #   for hook in hooks     goes through this tool's hooks
        #   event | {...}         a new dict: the event plus one more key
        #   "tool_response": ...  that key: the tool's own answer
        #   self.ask(hook, ...)   runs the hook and gives back what it says
        #   .get(..., sent)       reads "updatedToolOutput" from it; a hook
        #                         that returned none leaves sent as it was
        for hook in hooks:
            sent = self.ask(hook, event | {"tool_response": result["content"]}).get("updatedToolOutput", sent)

        # We return what the hooks made of the result, never the raw one they replaced, as a tool result that worked.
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
