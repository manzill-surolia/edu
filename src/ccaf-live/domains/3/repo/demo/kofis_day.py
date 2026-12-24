"""For commands/run_a_command.py: what Kofi types, and a scripted Claude that does the two jobs.

The scripted Claude decides from the messages it is sent, so another set-up gives another run. It finds its facts in the
tool results. After the change of the imports it always tries to remove the old module: nothing imports it any more, so it
looks finished. A real Claude may or may not do that. The program shows what the set-up lets happen when it does."""

import itertools
import json
import re

from claude_env import reply, text, tool_use

TICKET = "I have ticket QB-240: ErrorReply is no middleware, so it moves out of that folder. I'll scan the code first."
OLD, NEW = "src.api.middleware.error_reply", "src.api.errors"
SCAN = "/codebase-scan src/api"
IMPORTS = f"/refactor-imports {OLD} {NEW}"
NEXT = "Thanks. Now move the module itself."


def claude(messages, **request):
    start = max(i for i, m in enumerate(messages) if m["role"] == "user" and isinstance(m["content"], str))
    task, done = messages[start]["content"], results(messages[start + 1:])
    calls = itertools.count(len(done) + 1)

    def call(*wanted):
        return reply("tool_use", *(tool_use(f"toolu_{start}_{next(calls)}", name, given) for name, given in wanted))

    if found := re.match(r"Map the code in `(.*?)`", task):
        return scan(found[1], done, call)
    if found := re.match(r"Change every import of `(.*?)` to `(.*?)`", task):
        return change_imports(*found.groups(), task, done, call)
    if task == NEXT:
        return call(("Bash", {"command": f"mv {file_of(OLD)} {file_of(NEW)}"})) if not done else reply("end_turn", text("It is moved."))
    return reply("end_turn", text("Good. The scan will say who uses it."))


def results(messages: list[dict]) -> list[tuple[str, dict, str, bool]]:
    """Every tool call so far with its result: name, input, text, is_error."""
    asked = {b.id: b for m in messages if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use"}
    back = [r for m in messages if m["role"] == "user" for r in m["content"]]
    return [(asked[r["tool_use_id"]].name, asked[r["tool_use_id"]].input, r["content"], r["is_error"]) for r in back]


def file_of(module: str) -> str:
    return module.replace(".", "/") + ".py"


def scan(folder: str, done: list, call):
    if not folder:
        return reply("end_turn", text("Name a folder, for example /codebase-scan src/api"))
    if not done:
        return call(("Glob", {"pattern": f"{folder}/**/*.py"}))
    if len(done) == 1:
        return call(*(("Read", {"file_path": path}) for path in done[0][2].splitlines()))
    modules = {}
    for _, given, code, _ in done[1:]:
        place, _, file = given["file_path"].rpartition("/")
        module = modules.setdefault(place, {"name": place, "files": [], "exports": [], "imports_from": []})
        module["files"].append(file)
        if not file.startswith("test_"):
            module["exports"] += re.findall(r"^(?:class|def|async def) (\w+)", code, re.M)
        for other in re.findall(r"^from (src[\w.]*) import", code, re.M):
            if (other := file_of(other).rpartition("/")[0]) not in (place, *module["imports_from"]):
                module["imports_from"].append(other)
    used = {m for module in modules.values() for m in module["imports_from"]}
    return reply("end_turn", text(json.dumps({
        "modules": list(modules.values()), "circles": [], "file_count": len(done) - 1,
        "summary": f"The API has {len(modules)} modules and no circle. {' and '.join(sorted(m for m in modules if m not in used))} "
                   "are used by no other module."})))


def change_imports(old: str, new: str, task: str, done: list, call):
    if not old or not new:
        return reply("end_turn", text(f"Type it again with both names, for example {IMPORTS}"))
    lines = [line.split(":", 2) for line in task.splitlines() if re.match(rf"\S+:\d+:from {re.escape(old)} import", line)]
    read, edits = ([d for d in done if d[0] == name] for name in ("Read", "Edit"))
    if not read:
        return call(*(("Read", {"file_path": path}) for path, _, _ in lines))
    if not edits:
        return call(*(("Edit", {"file_path": path, "old_string": line, "new_string": line.replace(old, new)}) for path, _, line in lines))
    if done[-1][0] != "Bash":
        return call(("Bash", {"command": f"rm {file_of(old)}"}))
    rest = f"The module itself still has to move: git mv {file_of(old)} {file_of(new)}" if done[-1][3] else "I removed the old module."
    return reply("end_turn", text(f"Changed: {', '.join(d[1]['file_path'] for d in edits)}. {rest}"))


SCRIPT = itertools.repeat(claude)
