"""
S4.5 · Legacy code: a plan that changes, notes on disk, and picking the work up later
Scenario 4 · Developer Productivity with Claude

WHAT THE EXAM TESTS
  - An open-ended task ("add tests to this legacy code") needs an adaptive plan: map the code, rank what
    matters, start, and change the plan when you find something.
  - A scratchpad file keeps the findings outside the conversation, so they survive /compact and crashes.
  - Resume a session when most of what it knows is still true, and name the files that changed. When most
    of it is out of date, start a new session from the notes. Fork to try two approaches from one start.

EXAM TRAP
  Resuming after the code changed without saying so. The old file contents are still in the history, and
  Claude keeps reasoning about code that is gone.

RUN
  python 05_legacy_plan_and_sessions.py          scripted replies, no key needed
  python 05_legacy_plan_and_sessions.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import hashlib

from claude_env import get_client, reply, text, tool_use
from code_index import modules
from codetools import BUILT_IN, STR, Workspace, run_agent, say, schema

SYSTEM = """You plan tests for legacy code. Do not write the tests yet.
- Call write_plan before you read anything, with the modules in order of importance.
- Read the first modules. When you find something the plan did not expect, such as shared state or a
  hidden dependency, call note, then call write_plan again with a better order.
- Two or three modules are enough for one session. Finish with one or two sentences."""

STEPS = {"type": "array", "items": {"type": "string", "description": "file: what to test and why"}}
TOOLS = [BUILT_IN["Read"], BUILT_IN["Grep"],
         schema("write_plan", "Save the test plan, most important first. Replaces the earlier plan.", {"steps": STEPS}),
         schema("note", "Save one finding that matters later: the file, the fact, and why it matters.", {"finding": STR})]


def code_map(ws: Workspace) -> str:
    # Step 1: Map before planning. The more modules depend on one, the more a bug in it costs, so count
    # them, indirect ones too. The code counts this exactly and it is far shorter than the files.
    listing = {m["module"]: m["uses"] for m in modules(ws.root)}
    used_by = {name: {name} for name in listing if name.startswith("shop.")}
    for _ in listing:  # enough passes for the longest chain of imports
        for group in used_by.values():
            group |= {m for m, uses in listing.items() if group & set(uses) and m != "tests"}
    ranked = sorted(used_by, key=lambda name: (-len(used_by[name]), name))
    lines = [f"{name:<13} {len(used_by[name]) - 1} depend on it"
             + (", has tests" if name in listing["tests"] else "") for name in ranked]
    print("[1] map:\n" + "\n".join(f"      {line}" for line in lines))
    return "\n".join(lines)


class Scratchpad:
    """NOTES.md: the plan, the findings, and a fingerprint of every file Claude has read."""

    def __init__(self, ws: Workspace):
        self.ws, self.plan, self.findings, self.seen, self.version = ws, [], [], {}, 0

    def fingerprint(self, name: str) -> str:
        return hashlib.sha256(self.ws.text(name).encode()).hexdigest()[:8]

    def read(self, file_path: str) -> str:
        output = self.ws.Read(file_path)
        self.seen[file_path] = self.fingerprint(file_path)
        self.save()
        print(f"      read {file_path}")
        return output

    def note(self, finding: str) -> str:
        self.findings.append(" ".join(finding.split()))  # one line each, so load() can read it back
        self.save()
        say(finding, "      noted: ", " " * 13)
        return "noted"

    def write_plan(self, steps: list[str]) -> str:
        self.version += 1
        self.plan = [" ".join(step.split()) for step in steps]
        self.save()
        if self.version == 1:
            # Step 2: The first plan is a best guess from the map alone. It is allowed to be wrong: it only
            # has to say where to start.
            print("[2] first plan:")
        else:
            # Step 3: Something Claude read didn't fit, so it wrote a new plan. That is the difference from
            # a fixed list of steps, which would carry on in the old order.
            print(f"[3] plan changed (version {self.version}):")
        for n, step in enumerate(steps, 1):
            say(step, f"      {n}. ", " " * 9)
        return f"plan version {self.version} saved"

    def save(self) -> None:
        # Step 4: Write the notes to disk after every change, not at the end. If the session is compacted
        # or crashes, the file still has the plan, the findings and which version of each file was read.
        self.ws.Write("NOTES.md", "\n".join(
            [f"# Plan, version {self.version}", *(f"{n}. {s}" for n, s in enumerate(self.plan, 1)),
             "# Findings", *(f"- {f}" for f in self.findings),
             "# Files read", *(f"- {name} {mark}" for name, mark in self.seen.items())]))

    def load(self) -> Scratchpad:
        """Take over what an earlier session left in NOTES.md."""
        plan, _, rest = self.ws.text("NOTES.md").partition("\n# Findings")
        findings, _, seen = rest.partition("\n# Files read")
        self.version = int(plan.splitlines()[0].rsplit(" ", 1)[1])
        self.plan = [line.split(". ", 1)[1] for line in plan.splitlines()[1:]]
        self.findings = [line[2:] for line in findings.splitlines() if line]
        self.seen = dict(line[2:].rsplit(" ", 1) for line in seen.splitlines() if line)
        return self

    def changed(self) -> list[str]:
        """Files that are different now, or gone, since Claude read them."""
        now = self.ws.files()
        return [name for name, mark in self.seen.items() if name not in now or self.fingerprint(name) != mark]


def pick_up(history: list, pad: Scratchpad) -> tuple[list, dict]:
    """How to continue. Returns the messages to send, and the same choice as Agent SDK options."""
    # Step 5: Compare the files with their fingerprints. Mostly unchanged: resume, and name the changed
    # files so Claude reads those again and nothing else. Mostly changed: the history does more harm than
    # good, so start a new conversation from the notes. (Half is this page's rule of thumb.)
    changed = pad.changed()
    news = ("These files changed since you read them: " + ", ".join(changed) + ". Read them again. " if changed else "")
    ask = {"role": "user", "content": news + "Does the plan still hold? Answer in two sentences."}
    if 2 * len(changed) <= len(pad.seen):
        print(f"[5] {len(changed)} of {len(pad.seen)} files changed ({', '.join(changed) or 'none'}): resume")
        return [*history, ask], {"resume": "<session_id>"}
    print(f"[5] {len(changed)} of {len(pad.seen)} files changed: new session from NOTES.md")
    return [{"role": "user", "content": pad.ws.text("NOTES.md") + "\n\n" + ask["content"]}], {}


def fork(client, history: list, functions: dict, idea: str) -> None:
    # Step 6: A fork is a copy of the history that goes its own way. Both ideas start from everything
    # learned so far, neither sees the other, and the original can still be resumed.
    branch = [*history, {"role": "user", "content": f"Consider this approach only: {idea}. Its main risk, in one sentence?"}]
    say(idea, "[6] fork: ")
    read_only = {name: functions[name] for name in ("Read", "Grep")}  # a fork may look, not rewrite the shared plan
    say(run_agent(client, branch, SYSTEM, TOOLS[:2], read_only), "      Claude: ")


SCRIPT = [
    reply("tool_use", tool_use("t1", "write_plan", {"steps": [
        "shop/pricing.py: every price starts here", "shop/invoice.py: what customers pay", "shop/labels.py: printed price"]})),
    reply("tool_use", tool_use("t2", "Read", {"file_path": "shop/pricing.py"}),
          tool_use("t3", "Read", {"file_path": "shop/invoice.py"})),
    reply("tool_use", text("Invoices use a module-level tax rate. Does anything change it?"),
          tool_use("t4", "Read", {"file_path": "shop/tax.py"}),
          tool_use("t5", "Grep", {"pattern": r"\bRATE\b", "output_mode": "content"})),
    reply("tool_use", tool_use("t6", "note", {"finding": "shop/nightly.py sets tax.RATE to 0.175 and never resets it, "
                                                         "so invoices made later in the same process are too low"}),
          tool_use("t7", "write_plan", {"steps": [
              "shop/tax.py + shop/nightly.py: prove the rate leaks, before any invoice test",
              "shop/invoice.py: set tax.RATE in each test", "shop/pricing.py: add zones B and C",
              "shop/labels.py: printed price"]})),
    reply("end_turn", text("The nightly job changes the tax rate for whatever runs after it in the same process, "
                           "tests included, so that comes first.")),
    # Session 2
    reply("tool_use", tool_use("t8", "Read", {"file_path": "shop/pricing.py"})),
    reply("end_turn", text("Yes. Only the surcharge on heavy returns changed, so add a test for it to the pricing step; "
                           "the tax rate still comes first.")),
    # The two forks
    reply("end_turn", text("The tests would lock in the leaking tax rate as if it were intended.")),
    reply("end_turn", text("Archive totals could change, with no test yet to show it.")),
]


def main() -> None:
    client, ws = get_client(SCRIPT), Workspace()
    pad = Scratchpad(ws)

    def grep(**args) -> str:
        print(f"      searched for {args.get('pattern')}")
        return ws.Grep(**args)

    def tools_for(pad: Scratchpad) -> dict:
        return {"Read": pad.read, "Grep": grep, "write_plan": pad.write_plan, "note": pad.note}

    print("SESSION 1")
    history = [{"role": "user", "content": "Plan tests for this legacy code, most valuable first.\n\n" + code_map(ws)}]
    answer = run_agent(client, history, SYSTEM, TOOLS, tools_for(pad))
    say(answer, "    Claude: ")
    if answer.startswith("[stop"):  # a turn that was cut off can't be continued as it is
        return
    print(f"[4] NOTES.md: plan {pad.version}, {len(pad.findings)} finding(s), {len(pad.seen)} files read")

    print("\nSESSION 2, after a colleague fixed return_fee")
    ws.Edit("shop/pricing.py", "/ 2\n    if weight > 20:\n        fee += 9", "/ 2\n    if weight > 20:\n        fee += 4")
    pad = Scratchpad(ws).load()  # session 1's object is gone: what we know about the files comes from NOTES.md
    history, options = pick_up(history, pad)
    print(f"      SDK options: {', '.join(f'{k}={v!r}' for k, v in options.items()) or 'none, a new session'}")
    answer = run_agent(client, history, SYSTEM, TOOLS, tools_for(pad))
    say(answer, "    Claude: ")
    if answer.startswith("[stop"):  # the forks would copy the same cut-off turn
        return

    print("\nTWO APPROACHES")
    before = len(history)
    fork(client, history, tools_for(pad), "first write tests that record what the code does today")
    fork(client, history, tools_for(pad), "first fix the tax rate, then write tests")
    print("      SDK options: resume='<session_id>', fork_session=True")
    print(f"      original history unchanged: {len(history) == before}")


if __name__ == "__main__":
    main()
