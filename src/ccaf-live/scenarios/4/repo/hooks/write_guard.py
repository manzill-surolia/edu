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
        # Step 2: Check the target path before every write.
        #   Why: the agent may add files, never change existing ones.
        #   - Resolve the path first: it can be absolute or relative.
        #   - New .py files in shop/ are fine, and so are the agent's own.
        path = self.target(event)
        is_new = not path.exists() and path.suffix == ".py" and path.parent == self.root / "shop"
        allowed = is_new or path in self.created
        self.log(f"[2] before {event['tool_name']} {path.name}: {'ok' if allowed else 'refused'}")
        if allowed:
            return {}  # no opinion: the normal permission rules decide

        # Step 3: Refuse the write, and say what to do instead.
        #   Why: "not allowed" alone invites Claude to try another way in.
        #   - Claude reads this reason as the tool's result.
        reason = ("This agent only adds new .py files in shop/. Existing files are changed by a person: "
                  "give the change you need as a snippet in your answer.")
        self.log(wrapped(reason, "[3]     told Claude: ", " " * 8))
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}

    def after_tool(self, event: dict) -> dict:
        # Step 4: Check the written file on disk against the house rules.
        #   Why: Claude copies the old modules, bad habits included.
        #   - This is where those habits are caught.
        path = self.target(event)
        self.created.add(path)
        found = problems_in(path.read_text(encoding="utf-8"))
        self.log(f"[4] after {event['tool_name']} {path.name}: {len(found)} problem(s)")
        if not found:
            return {}

        # Step 5: Send the problems back with the tool's result.
        #   Why: Claude reads them right after its write and fixes the file.
        #   - The hook changes nothing itself.
        self.log(wrapped("; ".join(found), "[5]     told Claude: ", " " * 8))
        advice = "Fix this in the file you just wrote: " + "; ".join(found)
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": advice}}
