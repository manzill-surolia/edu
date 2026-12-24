"""
Two hooks around every write: one refuses it, one checks what was written.

  before_tool   PreToolUse    refuses a write to a file that existed
                              before the agent started
  after_tool    PostToolUse   checks the new file against
                              hooks/house_rules.py, tells Claude what to fix

Both take and return the same dicts as the Agent SDK's hooks.
agent/loop.py calls them, and so does the real SDK.
"""

from __future__ import annotations

from pathlib import Path

from agent.console import quiet, wrapped
from hooks.house_rules import problems_in


class WriteGuard:
    """The rules for one run. `created` holds the files this agent made, which it may therefore change again."""

    def __init__(self, root: Path, log=quiet):
        self.root, self.log = root, log
        self.created: set[Path] = set()

    def target(self, event: dict) -> Path:
        return (self.root / event["tool_input"]["file_path"]).resolve()

    #   Good practice: enforce a rule Claude must never break with a PreToolUse hook, because it runs before every matching tool call, while a rule in the prompt can still be missed.

    #   Bad practice: writing "never change existing files" only in the prompt: Claude usually follows it, but nothing stops the one call that doesn't.

    def before_tool(self, event: dict) -> dict:
        # Step 2:

        path = self.target(event)
        # A new .py file in shop/ may be written, and so may a file in self.created, one this agent made itself.
        is_new = not path.exists() and path.suffix == ".py" and path.parent == self.root / "shop"
        allowed = is_new or path in self.created
        self.log(f"[2] before {event['tool_name']} {path.name}: {'ok' if allowed else 'refused'}")
        if allowed:
            # An empty dict is no opinion: the normal permission rules decide.
            return {}

        #   Good practice: give every hook refusal a reason and an allowed next step; Claude reads the reason as the tool's result and can change course.

        #   Bad practice: refusing with a bare "not allowed": Claude learns only that this call failed, and may try another way to make the same change.

        # Step 3:

        reason = ("This agent only adds new .py files in shop/. Existing files are changed by a person: "
                  "give the change you need as a snippet in your answer.")
        self.log(wrapped(reason, "[3]     told Claude: ", " " * 8))
        # permissionDecision "deny" stops the tool; use_tool(name, args, functions, hooks) in agent/loop.py raises the reason, and Claude gets it as an error.
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}

    #   Good practice: check every file Claude writes with code in a PostToolUse hook, because a prompt asking for good code is followed most of the time, not every time.

    #   Bad practice: trusting the prompt alone: Claude copies the old modules' habits too, like labels.py's import of shop.compat, and nothing catches it.

    def after_tool(self, event: dict) -> dict:
        # Step 4:

        path = self.target(event)
        self.created.add(path)
        # problems_in(source) in hooks/house_rules.py checks that the file parses, has a docstring and type hints, and doesn't import shop.compat.
        found = problems_in(path.read_text(encoding="utf-8"))
        self.log(f"[4] after {event['tool_name']} {path.name}: {len(found)} problem(s)")
        if not found:
            return {}

        #   Good practice: send the exact problems back with the tool result from a PostToolUse hook, so Claude fixes them on its next turn; the hook runs after the write and can't undo it.

        #   Bad practice: only logging the problems for a person to read: Claude never sees them, so it ends the run believing the file is fine.

        # Step 5:

        self.log(wrapped("; ".join(found), "[5]     told Claude: ", " " * 8))
        advice = "Fix this in the file you just wrote: " + "; ".join(found)
        # additionalContext goes right behind the tool's own result: use_tool(name, args, functions, hooks) in agent/loop.py adds it.
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": advice}}
