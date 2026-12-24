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
            # Step 6: Skip the tool and send the hook's reason back as an error.
            #   Why: the reason is all that Claude learns about the rule.
            #   - So it has to name the allowed way.
            if said.get("permissionDecision") == "deny":
                self.log(f"[6] Claude gets: {said['permissionDecisionReason']}")
                return fail(said["permissionDecisionReason"])

        result = self.run_tool(name, args)
        if result["isError"]:
            return result  # as in the SDK, where a failed call has an event of its own, PostToolUseFailure
        hooks, sent = self.matching("PostToolUse", name), result["content"]
        # Step 2: Pass each result through the PostToolUse hooks first.
        #   Why: Claude hasn't seen the result yet, so a hook can still replace it.
        #   - What a hook returns as updatedToolOutput takes the result's place.
        #   - What the tool did can't be undone any more.
        if hooks:
            self.log(f"[2] {name} {next(iter(args.values()), '')} ran, and our code has the result first")
        for hook in hooks:
            sent = self.ask(hook, event | {"tool_response": result["content"]}).get("updatedToolOutput", sent)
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
