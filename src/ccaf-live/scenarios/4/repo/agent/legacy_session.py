"""
Plan tests for legacy code over two sessions, with notes kept on disk.

The plan changes as Claude learns; agent/scratchpad.py keeps it in NOTES.md.
  - Session 2 resumes or starts fresh, by how much of the code changed.
  - Two forks try two ideas from the same history.

Run:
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
    # Step 1: Understand legacy systems by first mapping structure, identifying high-impact areas: who depends on what.
    #
    #   The job is "plan tests for this legacy code", and nobody knows where to start. A module that many others depend on, like shop.pricing, costs the most when it breaks, so it is a high-impact area.
    #
    #   Good practice: give Claude a short map of who depends on what before it plans, because it starts knowing nothing about your code, and the full code costs far more context.
    #   Bad practice: asking for a test plan with no map: Claude guesses where to start, or reads file after file to find out, and the plan may start in the wrong place.
    #
    #   So before Claude plans anything, code counts the modules that depend on each one, directly or not, in a map far shorter than the files: code_map(ws).
    # modules(root) gives every module of the copy and the project modules it imports.
    listing = {m["module"]: m["uses"] for m in modules(ws.root)}
    used_by = {name: {name} for name in listing if name.startswith("shop.")}
    # One pass per module is enough for the longest chain of imports, so modules that depend on it only indirectly count too; tests don't count.
    for _ in listing:
        for group in used_by.values():
            group |= {m for m, uses in listing.items() if group & set(uses) and m != "tests"}
    # The map lists the modules with the most dependents first, and says which ones the old tests already cover.
    ranked = sorted(used_by, key=lambda name: (-len(used_by[name]), name))
    return "\n".join(f"{name:<13} {len(used_by[name]) - 1} depend on it"
                     + (", has tests" if name in listing["tests"] else "") for name in ranked)


def pick_up(history: list, pad: Scratchpad, log=quiet) -> tuple[list, dict]:
    """How to continue. Returns the messages to send, and the same choice as Agent SDK options."""
    if NOTES not in pad.ws.files():  # nothing to load or to compare: ask session 1's question again
        log("[5] session 1 left no notes: new session with its question")
        return history[:1], {}

    # Step 5: Choose between session resumption and starting fresh with injected summaries, by how much code changed.
    #
    #   Between the two sessions a colleague fixed return_fee in shop/pricing.py. The old conversation still holds that file as it was, and a stale tool result like that does more harm than good.
    #
    #   Good practice: name the changed files when you resume a session after code changed, so Claude reads them again; if much changed, start fresh from saved notes.
    #   Bad practice: resuming without a word about the changes: the old tool results still show the old code, and Claude treats them as current.
    #
    #   So each file read is compared with its fingerprint, a short hash of its contents saved in the notes: at most half changed, resume and name the changed ones; more, start anew from the notes: pick_up(history, pad, log).
    # pad.changed() lists the files whose fingerprint no longer matches, or that are gone, since Claude read them.
    changed = pad.changed()
    # Informing a resumed session about specific file changes lets Claude read just those again, not the whole project.
    news = f"These files changed since you read them: {', '.join(changed)}. Read them again. " if changed else ""
    ask = {"role": "user", "content": news + "Does the plan still hold? Answer in two sentences."}
    # Half the files read is this project's rule of thumb: at most half changed, resume the same session.
    if 2 * len(changed) <= len(pad.seen):
        log(f"[5] {len(changed)} of {len(pad.seen)} files changed ({', '.join(changed) or 'none'}): resume")
        return [*history, ask], {"resume": "<session_id>"}
    # More changed: a new conversation that starts from the text of NOTES.md, the plan and findings, and the same question.
    log(f"[5] {len(changed)} of {len(pad.seen)} files changed: new session from {NOTES}")
    return [{"role": "user", "content": pad.ws.text(NOTES) + "\n\n" + ask["content"]}], {}


def fork(client, history: list, pad: Scratchpad, idea: str) -> str:
    # Step 6: Use fork_session for creating independent branches from a shared analysis baseline, one per idea.
    #
    #   The team can't decide: first write tests that record what the code does today, or first fix the tax rate? Each idea should be weighed with all that was learned, without one answer colouring the other.
    #
    #   Good practice: fork the session (fork_session in the Agent SDK) once per idea, so each starts from the same findings and neither answer can colour the other.
    #   Bad practice: asking about both ideas one after the other in one conversation: the first answer stays in the context and shapes the second.
    #
    #   So each idea gets its own copy of the history, and the original stays as it was, so it can still be resumed: fork(client, history, pad, idea).
    # The question goes into [*history, ...], a new list, so only this branch gets it and history stays as it was.
    question = f"Consider this approach only: {idea}. Its main risk, in one sentence?"
    branch = [*history, {"role": "user", "content": question}]
    # A fork gets only Read and Grep from pad.functions(), so it may look at the code but not change the shared plan.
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
    # A new process has no pad object.
    #   - The plan, findings and fingerprints come from NOTES.md.
    #   - The messages come from the resumed session.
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
