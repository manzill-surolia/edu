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

    #   Good practice: enforce a rule the agent must never break with a PreToolUse hook, because it runs before every matching tool call, while a rule in the prompt can still be missed.

    #   Bad practice: writing "never change existing files" only in the prompt: the model usually follows it, but nothing stops the one call that doesn't.

    # before_tool(): the PreToolUse hook; it lets a write go on, or refuses it before it runs.
    #   def before_tool(...)  makes a method with this name; guarded() in
    #                         agent/boilerplate.py ties it to Write|Edit,
    #                         and use_tool() in agent/loop.py calls it
    #   self                  the WriteGuard of this run
    #   event: dict           input: the call, {"tool_name": "Edit",
    #                         "tool_input": {"file_path": "run.py", ...}}
    #   -> dict               returns {} to let it go on, or a refusal
    def before_tool(self, event: dict) -> dict:
        # Step 2:

        # self.target(event) gives the full path of the file the tool wants to write (event["tool_input"]["file_path"] inside the copy).
        path = self.target(event)

        # is_new is True only for a .py file that doesn't exist yet and goes straight into shop/: a new module, never an old one.
        #   not path.exists()                  no such file yet
        #   path.suffix == ".py"               a Python file
        #   path.parent == self.root / "shop"  right in shop/, not deeper
        #   and                                True only when all three are
        is_new = not path.exists() and path.suffix == ".py" and path.parent == self.root / "shop"

        # The write is allowed for a new file, or for a file in self.created, one this agent made itself.
        allowed = is_new or path in self.created

        # If the write is allowed, we name the decision "ok".
        if allowed:
            decision = "ok"
        else:
            # If not, we name it "refused".
            decision = "refused"

        # We log the tool's name, the file's name and the decision: "before Write return_labels.py: ok".
        self.log(f"[2] before {event['tool_name']} {path.name}: {decision}")

        # If it is allowed, we return an empty dict, which is no opinion: the normal permission rules decide.
        if allowed:
            return {}

        #   Good practice: give every hook refusal a reason and an allowed next step; the model reads the reason as the tool's result and can change course.

        #   Bad practice: refusing with a bare "not allowed": the model learns only that this call failed, and may try another way to make the same change.

        # Step 3:

        # reason says why the write is refused and what to do instead: give the change as a snippet in the answer.
        reason = ("This agent only adds new .py files in shop/. Existing files are changed by a person: "
                  "give the change you need as a snippet in your answer.")

        # We log the reason, wrapped by wrapped() to fit a narrow terminal.
        #   "[3] ..."  the label in front of the first line
        #   " " * 8    eight spaces in front of each next line
        self.log(wrapped(reason, "[3]     told Claude: ", " " * 8))

        # We return a refusal: permissionDecision "deny" stops the tool; use_tool(name, args, functions, hooks) in agent/loop.py raises the reason, and the model gets it as an error.
        #   "hookSpecificOutput": {...}         what this hook decides
        #   "hookEventName": "PreToolUse"       which hook answers
        #   "permissionDecision": "deny"        the tool must not run
        #   "permissionDecisionReason": reason  the words the model reads
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}

    #   Good practice: check every file the agent writes with code in a PostToolUse hook, because a prompt asking for good code is followed most of the time, not every time.

    #   Bad practice: trusting the prompt alone: the model copies the old modules' habits too, like labels.py's import of shop.compat, and nothing catches it.

    # after_tool(): the PostToolUse hook; it checks the file the tool just wrote.
    #   def after_tool(...)  makes a method with this name; guarded() in
    #                        agent/boilerplate.py ties it to Write|Edit,
    #                        and use_tool() in agent/loop.py calls it
    #   self                 the WriteGuard of this run
    #   event: dict          input: the call, {"tool_name": "Write",
    #                        "tool_input": {"file_path":
    #                        "shop/return_labels.py", ...}}
    #   -> dict              returns {}, or advice the model reads
    def after_tool(self, event: dict) -> dict:
        # Step 4:

        # self.target(event) gives the full path of the file just written.
        path = self.target(event)

        # We add it to self.created, so this agent may change its own file again.
        self.created.add(path)

        # problems_in(source) in hooks/house_rules.py checks that the file's text parses, has a docstring and type hints, and doesn't import shop.compat.
        #   path.read_text(encoding="utf-8")  the file's text on disk
        #   problems_in(...)                  the problems; [] if none
        found = problems_in(path.read_text(encoding="utf-8"))

        # We log the tool's name, the file's name and how many problems were found.
        self.log(f"[4] after {event['tool_name']} {path.name}: {len(found)} problem(s)")

        # If nothing was found, we return an empty dict: nothing to add.
        if not found:
            return {}

        #   Good practice: send the exact problems back with the tool result from a PostToolUse hook, so the model fixes them on its next turn; the hook runs after the write and can't undo it.

        #   Bad practice: only logging the problems for a person to read: the model never sees them, so it ends the run believing the file is fine.

        # Step 5:

        # We join the problems into one text, with "; " between them (str.join()).
        problems = "; ".join(found)

        # We wrap that text with wrapped() to fit a narrow terminal.
        #   "[5] ..."  the label in front of the first line
        #   " " * 8    eight spaces in front of each next line
        told = wrapped(problems, "[5]     told Claude: ", " " * 8)

        # We log the wrapped problems.
        self.log(told)

        # advice asks for the problems to be fixed in the file just written, and lists them.
        advice = "Fix this in the file you just wrote: " + "; ".join(found)

        # We return the advice as additionalContext, which goes right behind the tool's own result: use_tool(name, args, functions, hooks) in agent/loop.py adds it.
        #   "hookEventName": "PostToolUse"  which hook answers
        #   "additionalContext": advice     the words the model reads
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": advice}}
