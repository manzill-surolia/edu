"""
S4.5 · Legacy code: a plan that changes, notes on disk, picking up later
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - An open-ended task ("add tests to this legacy code") needs dynamic
    decomposition: map the code, rank what matters, start, and change
    the plan when you find something.
  - A scratchpad file keeps the findings outside the conversation, so
    they survive /compact and crashes.
  - Resume a session when most of what it knows is still true, and name
    the files that changed. When most of it is out of date, start a new
    session from the notes.
  - `claude --resume <session-name>` continues a named session. In the
    Agent SDK it is resume="<session id>".
  - Fork a session to try two approaches from one shared start:
    fork_session=True in the Agent SDK.

KEY IDEAS
  - A fixed chain of prompts (prompt chaining) fits a task whose steps
    you know. Here the third file Claude reads changes the order of the
    work.
  - Distractor: "resume the session, Claude will notice the edit".
    Wrong: the old file contents are still in the history, and Claude
    reasons about code that is gone. Name the changed files.
  - Distractor: "always start a new session after a change". Wrong when
    one file of three changed: you pay again to learn what was still
    true.
  - Distractor: "try both approaches one after the other in the same
    session". Wrong: the first one colours the second. Two forks don't
    see each other.

RUN
  python -m agent.legacy_session          scripted replies, no key
  python -m agent.legacy_session --live   real Claude, key in .env
"""

from __future__ import annotations

from agent.coding_tools import CodingTools
from agent.console import quiet, wrapped
from agent.loop import run_agent
from agent.scratchpad import NOTES, READ_ONLY, TOOLS, Scratchpad
from mcp_server.code_index import modules

SYSTEM = """You plan tests for legacy code. Do not write the tests yet.
- Call write_plan before you read anything, with the modules in order of importance.
- Read the first modules. When you find something the plan did not expect, such as shared state or a
  hidden dependency, call note, then call write_plan again with a better order.
- Two or three modules are enough for one session. Finish with one or two sentences."""


def code_map(ws: CodingTools) -> str:
    # Step 1: Map before planning. The more modules depend on one, the more a bug in it costs, so count
    # them, indirect ones too. The code counts this exactly and it is far shorter than the files.
    listing = {m["module"]: m["uses"] for m in modules(ws.root)}
    used_by = {name: {name} for name in listing if name.startswith("shop.")}
    for _ in listing:  # enough passes for the longest chain of imports
        for group in used_by.values():
            group |= {m for m, uses in listing.items() if group & set(uses) and m != "tests"}
    ranked = sorted(used_by, key=lambda name: (-len(used_by[name]), name))
    return "\n".join(f"{name:<13} {len(used_by[name]) - 1} depend on it"
                     + (", has tests" if name in listing["tests"] else "") for name in ranked)


def pick_up(history: list, pad: Scratchpad, log=quiet) -> tuple[list, dict]:
    """How to continue. Returns the messages to send, and the same choice as Agent SDK options."""
    if NOTES not in pad.ws.files():  # nothing to load or to compare: ask session 1's question again
        log("[5] session 1 left no notes: new session with its question")
        return history[:1], {}

    # Step 5: Compare the files with their fingerprints. Mostly unchanged: resume, and name the changed
    # files so Claude reads those again and nothing else. Mostly changed: the history does more harm than
    # good, so start a new conversation from the notes. (Half is this project's rule of thumb.)
    changed = pad.changed()
    news = f"These files changed since you read them: {', '.join(changed)}. Read them again. " if changed else ""
    ask = {"role": "user", "content": news + "Does the plan still hold? Answer in two sentences."}
    if 2 * len(changed) <= len(pad.seen):
        log(f"[5] {len(changed)} of {len(pad.seen)} files changed ({', '.join(changed) or 'none'}): resume")
        return [*history, ask], {"resume": "<session_id>"}
    log(f"[5] {len(changed)} of {len(pad.seen)} files changed: new session from {NOTES}")
    return [{"role": "user", "content": pad.ws.text(NOTES) + "\n\n" + ask["content"]}], {}


def fork(client, history: list, pad: Scratchpad, idea: str) -> str:
    # Step 6: A fork is a copy of the history that goes its own way. Both ideas start from everything
    # learned so far, neither sees the other, and the original can still be resumed. A fork may look at
    # the code, but not rewrite the shared plan.
    question = f"Consider this approach only: {idea}. Its main risk, in one sentence?"
    branch = [*history, {"role": "user", "content": question}]
    looking = {name: pad.functions()[name] for name in ("Read", "Grep")}
    return run_agent(client, branch, SYSTEM, READ_ONLY, looking)


def main() -> None:
    from claude_env import get_client
    from demo.session_replies import COLLEAGUE_EDIT, IDEAS, SCRIPT, TASK
    from explain import explained

    say = explained({
        1: "The job is a test plan for old code. Map it first: the more modules depend on one, the more a bug in it costs.",
        2: "This is a best guess from the map alone. It may be wrong: it only has to say where to start.",
        3: "When a finding doesn't fit the plan, Claude writes a new one. A fixed list of steps would keep the old order.",
        4: "The notes go to disk after every change, not at the end, so they survive a crash or a shortened conversation.",
        5: "Resume when most files are unchanged, and name the changed ones: the conversation still holds their old contents.",
        6: "A fork is a copy of the conversation. Both ideas start from the same knowledge, and neither sees the other.",
    })

    client, ws = get_client(SCRIPT), CodingTools()
    pad = Scratchpad(ws, log=say)

    print("SESSION 1")
    overview = code_map(ws)
    say(wrapped(overview, "[1] map:\n      "))
    history = [{"role": "user", "content": f"{TASK}\n\n{overview}"}]
    answer = run_agent(client, history, SYSTEM, TOOLS, pad.functions())
    print(wrapped(answer, "    Claude: "))
    if answer.startswith("[stop"):  # a turn that was cut off can't be continued as it is
        return
    saved = f"plan {pad.version}, {len(pad.findings)} finding(s), {len(pad.seen)} files read"
    say(f"[4] {NOTES}: {saved if NOTES in ws.files() else 'not written'}")

    print("\nSESSION 2, after a colleague fixed return_fee")
    ws.Edit(**COLLEAGUE_EDIT)
    # A new process has no pad object: the plan, the findings and the fingerprints come from NOTES.md, and the
    # messages from the resumed session.
    pad = Scratchpad(ws, log=say).load()
    history, options = pick_up(history, pad, log=say)
    print(f"      SDK options: {', '.join(f'{k}={v!r}' for k, v in options.items()) or 'none, a new session'}")
    answer = run_agent(client, history, SYSTEM, TOOLS, pad.functions())
    print(wrapped(answer, "    Claude: "))
    if answer.startswith("[stop"):  # the forks would copy the same cut-off turn
        return

    print("\nTWO APPROACHES")
    before = len(history)
    for idea in IDEAS:
        say(wrapped(idea, "[6] fork: "))
        print(wrapped(fork(client, history, pad, idea), "      Claude: "))
    print("      SDK options: resume='<session_id>', fork_session=True")
    print(f"      original history unchanged: {len(history) == before}")


if __name__ == "__main__":
    main()
