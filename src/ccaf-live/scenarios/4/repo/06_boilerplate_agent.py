"""
S4.6 · A boilerplate agent that hooks keep in bounds
Scenario 4 · Developer Productivity with Claude

WHAT THE EXAM TESTS
  - A PreToolUse hook runs before the tool and can refuse the call. The reason you give goes to Claude.
  - A PostToolUse hook runs after the tool. It can't undo the call, but it can send Claude something to fix.
  - Use a hook for a rule that must hold every time. A line in the prompt is followed most of the time.

EXAM TRAP
  Protecting files with a PostToolUse hook. By the time it runs, the old file is already overwritten.

RUN
  python 06_boilerplate_agent.py          scripted replies, no key needed
  python 06_boilerplate_agent.py --live   a real Agent SDK agent, with the same two hooks
"""

from __future__ import annotations

import ast
from pathlib import Path

from claude_env import LIVE, MODEL, get_client, reply, require_key, text, tool_use
from codetools import BUILT_IN, LEGACY, Workspace, run_agent, say

SYSTEM = "You write boilerplate for the Depot codebase, following the pattern of the existing modules. Be brief."
TASK = ("Add shop/return_labels.py with price_line(weight, zone), the price line for a RETURN parcel. Follow the "
        "pattern of shop/labels.py, then add a 'return-label' command for it to run.py.")

created: set[Path] = set()  # files this agent made, which it may therefore change again


async def only_new_files(input_data: dict, tool_use_id: str | None, context) -> dict:
    # Step 2: Before a write, look at the target. The path can be absolute or relative, so resolve it before
    # comparing. New Python files inside shop/ are fine, and so are files this agent made itself.
    root = Path(input_data["cwd"]).resolve()
    target = (root / input_data["tool_input"]["file_path"]).resolve()
    allowed = target in created or (not target.exists() and target.suffix == ".py" and target.parent == root / "shop")
    print(f"[2] before {input_data['tool_name']} {target.name}: {'ok' if allowed else 'refused'}")

    if allowed:
        return {}  # no opinion: the normal permission rules decide

    # Step 3: Refuse, and say what to do instead. Claude reads this reason as the tool's result. "Not
    # allowed" alone invites it to try another way in.
    reason = ("This agent only adds new .py files in shop/. Existing files are changed by a person: "
              "give the change you need as a snippet in your answer.")
    say(reason, "[3]     told Claude: ", " " * 8)
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def problems_in(source: str) -> list[str]:
    """The team's rules for new modules, checked by code."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"syntax error on line {exc.lineno}: {exc.msg}"]
    found = [] if ast.get_docstring(tree) else ["the module has no docstring"]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module == "shop.compat" or any(a.name == "compat" for a in node.names)):
            found.append("it imports shop.compat, which only holds old names: import shop.pricing")
        if isinstance(node, ast.FunctionDef) and (node.returns is None or any(a.annotation is None for a in node.args.args)):
            found.append(f"{node.name} has no type hints")
    return found


async def check_new_file(input_data: dict, tool_use_id: str | None, context) -> dict:
    # Step 4: After a write that worked, check the file on disk. The old modules are the pattern Claude was
    # told to follow, so it also copies their bad habits. This is where that is caught.
    target = (Path(input_data["cwd"]) / input_data["tool_input"]["file_path"]).resolve()
    created.add(target)
    found = problems_in(target.read_text(encoding="utf-8"))
    print(f"[4] after {input_data['tool_name']} {target.name}: {len(found)} problem(s)")
    if not found:
        return {}

    # Step 5: Send the problems along with the tool's result. The hook changes nothing itself: Claude reads
    # this right after its own write and corrects the file in the next round.
    say("; ".join(found), "[5]     told Claude: ", " " * 8)
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                   "additionalContext": "Fix this in the file you just wrote: " + "; ".join(found)}}


# Step 1: Tie each hook to its event and to the tools that write files. The agent gets no Bash: a shell
# command can write files too, and this matcher would never see it.
MATCHER = "Write|Edit"
HOOKS = {"PreToolUse": only_new_files, "PostToolUse": check_new_file}
TOOLS = ["Read", "Grep", "Glob", "Write", "Edit"]


def finish(coroutine) -> dict:
    """Run an async hook that never waits for anything, without an event loop (the browser has its own)."""
    try:
        coroutine.send(None)
    except StopIteration as done:
        return done.value or {}
    raise RuntimeError("this hook waits for something: run it with asyncio")


def with_hooks(name: str, tool, root: Path):
    """What the Agent SDK does around a tool call, in short: ask the first hook, run the tool, tell the second."""
    def call(**args) -> str:
        event = {"tool_name": name, "tool_input": args, "cwd": str(root)}
        before = finish(HOOKS["PreToolUse"]({**event, "hook_event_name": "PreToolUse"}, None, None))
        decision = before.get("hookSpecificOutput", {})
        if decision.get("permissionDecision") == "deny":
            raise PermissionError(decision["permissionDecisionReason"])
        output = tool(**args)
        after = finish(HOOKS["PostToolUse"]({**event, "hook_event_name": "PostToolUse", "tool_response": output}, None, None))
        extra = after.get("hookSpecificOutput", {}).get("additionalContext")
        return f"{output}\n{extra}" if extra else output
    return call if name in MATCHER.split("|") else tool


FIRST = '''"""The price line printed on a return label."""
from shop import compat


def price_line(weight, zone):
    return "RETURN ZONE %s  %.2f" % (zone, compat.calc(weight, zone))
'''
FIXED = '''"""The price line printed on a return label."""
from shop.pricing import return_fee


def price_line(weight: float, zone: str) -> str:
    return f"RETURN ZONE {zone}  {return_fee(weight, zone):.2f}"
'''
SCRIPT = [
    reply("tool_use", tool_use("t1", "Read", {"file_path": "shop/labels.py"}), tool_use("t2", "Read", {"file_path": "run.py"})),
    reply("tool_use", tool_use("t3", "Write", {"file_path": "shop/return_labels.py", "content": FIRST})),
    reply("tool_use", tool_use("t4", "Write", {"file_path": "shop/return_labels.py", "content": FIXED})),
    reply("tool_use", tool_use("t5", "Edit", {"file_path": "run.py", "old_string": '"nightly": nightly.run}',
                                              "new_string": '"nightly": nightly.run, "return-label": return_labels.price_line}'})),
    reply("end_turn", text("shop/return_labels.py is ready. I may not edit run.py, so please add this yourself: import "
                           "return_labels, and \"return-label\": return_labels.price_line in COMMANDS.")),
]


async def run_live(ws: Workspace) -> None:
    """The same hooks, passed to the real Agent SDK."""
    from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, HookMatcher, ResultMessage

    options = ClaudeAgentOptions(
        cwd=ws.root, model=MODEL, system_prompt=SYSTEM, max_turns=20,
        tools=TOOLS, allowed_tools=["Read", "Grep", "Glob"], permission_mode="acceptEdits",
        setting_sources=[],  # don't load your own Claude Code settings into this run
        # on_failure="block": if the guard itself crashes, the write is refused instead of let through.
        hooks={"PreToolUse": [HookMatcher(matcher=MATCHER, hooks=[only_new_files], on_failure="block")],
               "PostToolUse": [HookMatcher(matcher=MATCHER, hooks=[check_new_file])]})
    async with ClaudeSDKClient(options=options) as client:
        await client.query(TASK)
        async for message in client.receive_response():
            if isinstance(message, ResultMessage):
                print()
                say(message.result or "no answer", f"answer ({message.subtype}): ")


def report(ws: Workspace) -> None:
    # Step 6: Compare the folder with the original. This is the promise the hook makes: files were added,
    # and nothing that existed is different.
    old = [p.relative_to(LEGACY).as_posix() for p in sorted(LEGACY.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    changed = [name for name in old if ws.text(name) != (LEGACY / name).read_text(encoding="utf-8")]
    added = [name for name in ws.files() if name not in old]
    print(f"\n[6] existing files changed: {len(changed)} of {len(old)}")
    print(f"    added: {', '.join(added) or 'nothing'}")
    for name in added:
        print(f"    {name}: {len(problems_in(ws.text(name)))} problem(s) left")


def main() -> None:
    ws = Workspace()
    say(TASK, "task: ")
    print(f"\n[1] hooks on {MATCHER}: {', '.join(HOOKS)}; no Bash")
    if LIVE:
        import asyncio

        require_key()
        asyncio.run(run_live(ws))
    else:
        functions = {name: with_hooks(name, getattr(ws, name), ws.root) for name in TOOLS}
        answer = run_agent(get_client(SCRIPT), [{"role": "user", "content": TASK}], SYSTEM,
                           [BUILT_IN[name] for name in TOOLS], functions)
        print()
        say(answer, "answer: ")
    report(ws)


if __name__ == "__main__":
    main()
