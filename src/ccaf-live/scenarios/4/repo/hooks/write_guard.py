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

    def before_tool(self, event: dict) -> dict:
        # Step 2: Use hook patterns that intercept outgoing tool calls to enforce compliance rules: check the path first.
        #
        #   The team's rule is that this agent may add new .py files in shop/, but never change a file that was there before. A PreToolUse hook runs before the tool does, so it can still say no.
        #
        #   Good practice: enforce a rule Claude must never break with a PreToolUse hook, because it runs before every matching tool call, while a rule in the prompt can still be missed.
        #   Bad practice: writing "never change existing files" only in the prompt: Claude usually follows it, but nothing stops the one call that doesn't.
        #
        #   So before every Write and Edit, the hook looks at the file it would touch: before_tool(event).
        # self.target(event) resolves the path first, because Claude may give it absolute or relative.
        path = self.target(event)
        # A new .py file in shop/ may be written, and so may a file in self.created, one this agent made itself.
        is_new = not path.exists() and path.suffix == ".py" and path.parent == self.root / "shop"
        allowed = is_new or path in self.created
        self.log(f"[2] before {event['tool_name']} {path.name}: {'ok' if allowed else 'refused'}")
        if allowed:
            # An empty dict is no opinion: the normal permission rules decide.
            return {}

        # Step 3: Block policy-violating actions and redirect to alternative workflows: a person makes the change.
        #
        #   The agent tries to Edit run.py to add the new command, but run.py existed before. A bare "not allowed" invites Claude to try another way in, so the refusal says what to do instead.
        #
        #   Good practice: give every hook refusal a reason and an allowed next step; Claude reads the reason as the tool's result and can change course.
        #   Bad practice: refusing with a bare "not allowed": Claude learns only that this call failed, and may try another way to make the same change.
        #
        #   So the hook denies the call and gives the reason, which Claude reads as the tool's result: before_tool(event).
        # The reason redirects the work: give the change for run.py as a snippet in the answer, for a person to make.
        reason = ("This agent only adds new .py files in shop/. Existing files are changed by a person: "
                  "give the change you need as a snippet in your answer.")
        self.log(wrapped(reason, "[3]     told Claude: ", " " * 8))
        # permissionDecision "deny" stops the tool; use_tool(name, args, functions, hooks) in agent/loop.py raises the reason, and Claude gets it as an error.
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}

    def after_tool(self, event: dict) -> dict:
        # Step 4: Check the written file on disk against the house rules: use hooks for deterministic guarantees.
        #
        #   Claude copies the pattern of the old modules, bad habits included: labels.py imports shop.compat and has no type hints. A prompt can ask for better, but only code checks every file, every time.
        #
        #   Good practice: check every file Claude writes with code in a PostToolUse hook, because a prompt asking for good code is followed most of the time, not every time.
        #   Bad practice: trusting the prompt alone: Claude copies the old modules' habits too, like labels.py's import of shop.compat, and nothing catches it.
        #
        #   So after every Write and Edit, a PostToolUse hook reads the file on disk and runs the team's rules on it: after_tool(event).
        # The file is now the agent's own, so self.created lets it write the file again to fix it.
        path = self.target(event)
        self.created.add(path)
        # problems_in(source) in hooks/house_rules.py checks that the file parses, has a docstring and type hints, and doesn't import shop.compat.
        found = problems_in(path.read_text(encoding="utf-8"))
        self.log(f"[4] after {event['tool_name']} {path.name}: {len(found)} problem(s)")
        if not found:
            return {}

        # Step 5: Send the problems back: intercept tool results for transformation before the model processes them.
        #
        #   The write has already happened, so this hook can't undo it, and it changes nothing in the file itself. What it can change is what Claude reads next.
        #
        #   Good practice: send the exact problems back with the tool result from a PostToolUse hook, so Claude fixes them on its next turn; the hook runs after the write and can't undo it.
        #   Bad practice: only logging the problems for a person to read: Claude never sees them, so it ends the run believing the file is fine.
        #
        #   So the problems are added to the tool's result, and Claude fixes the file in the next round: after_tool(event).
        # The log shows the problems, and advice names every one of them for Claude, in one line.
        self.log(wrapped("; ".join(found), "[5]     told Claude: ", " " * 8))
        advice = "Fix this in the file you just wrote: " + "; ".join(found)
        # additionalContext goes right behind the tool's own result: use_tool(name, args, functions, hooks) in agent/loop.py adds it.
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": advice}}
