"""
S4.6 · Two hooks around every write: one refuses it, one checks what was written

  before_tool   PreToolUse    refuses a write to any file that was there before the agent started
  after_tool    PostToolUse   checks the new file against hooks/house_rules.py and tells Claude what to fix

Both take and return the same dicts as the Agent SDK's hooks. agent/loop.py calls them, and so does the real SDK.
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
        # Step 2: Before a write, look at the target. The path can be absolute or relative, so resolve it before
        # comparing. New Python files inside shop/ are fine, and so are files this agent made itself.
        path = self.target(event)
        is_new = not path.exists() and path.suffix == ".py" and path.parent == self.root / "shop"
        allowed = is_new or path in self.created
        self.log(f"[2] before {event['tool_name']} {path.name}: {'ok' if allowed else 'refused'}")
        if allowed:
            return {}  # no opinion: the normal permission rules decide

        # Step 3: Refuse, and say what to do instead. Claude reads this reason as the tool's result. "Not
        # allowed" alone invites it to try another way in.
        reason = ("This agent only adds new .py files in shop/. Existing files are changed by a person: "
                  "give the change you need as a snippet in your answer.")
        self.log(wrapped(reason, "[3]     told Claude: ", " " * 8))
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}

    def after_tool(self, event: dict) -> dict:
        # Step 4: After a write that worked, check the file on disk. The old modules are the pattern Claude was
        # told to follow, so it also copies their bad habits. This is where that is caught.
        path = self.target(event)
        self.created.add(path)
        found = problems_in(path.read_text(encoding="utf-8"))
        self.log(f"[4] after {event['tool_name']} {path.name}: {len(found)} problem(s)")
        if not found:
            return {}

        # Step 5: Send the problems along with the tool's result. The hook changes nothing itself: Claude reads
        # this right after its own write and corrects the file in the next round.
        self.log(wrapped("; ".join(found), "[5]     told Claude: ", " " * 8))
        advice = "Fix this in the file you just wrote: " + "; ".join(found)
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": advice}}
