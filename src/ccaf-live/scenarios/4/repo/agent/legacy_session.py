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


#   Good practice: give the model a short map of who depends on what before it plans, because it starts knowing nothing about your code, and the full code costs far more context.

#   Bad practice: asking for a test plan with no map: the model guesses where to start, or reads file after file to find out, and the plan may start in the wrong place.

# We define code_map(): it writes a short map of the copy ws as text (-> str): each shop module, how many modules depend on it, and whether it has tests.
def code_map(ws: CodingTools) -> str:
    # Step 1:

    # modules(ws.root) from mcp_server/code_index.py lists every module and the project modules it imports; we keep them as {module: uses} (the braces are a short for loop).
    listing = {m["module"]: m["uses"] for m in modules(ws.root)}

    # For each module whose name starts with "shop." (startswith), used_by starts a set holding only the module itself; the modules that depend on it are added below.
    used_by = {name: {name} for name in listing if name.startswith("shop.")}

    # We repeat once per module, which is enough for the longest chain of imports, so modules that depend on it only indirectly count too.
    for _ in listing:
        # We go through each module's set of dependents (used_by.values()).
        for group in used_by.values():
            # We add (`|=`) every module that imports something in the set (`group & set(uses)` is what they share); tests doesn't count.
            group |= {m for m, uses in listing.items() if group & set(uses) and m != "tests"}

    # sorted() puts the modules with the most dependents first (the minus sign reverses the count), and same counts in name order.
    ranked = sorted(used_by, key=lambda name: (-len(used_by[name]), name))

    # One line per module: its name padded to 13 characters (`:<13`), its dependents without itself (- 1), and ", has tests" if the old tests import it.
    return "\n".join(f"{name:<13} {len(used_by[name]) - 1} depend on it"
                     + (", has tests" if name in listing["tests"] else "") for name in ranked)


# We define pick_up(): it decides how session 2 goes on, and returns (-> tuple) the messages to send and the same choice as Agent SDK options.
def pick_up(history: list, pad: Scratchpad, log=quiet) -> tuple[list, dict]:
    # If session 1 left no NOTES.md in the copy, there is nothing to load or to compare, so we ask session 1's question again.
    if NOTES not in pad.ws.files():
        # We log that a new session starts with session 1's question.
        log("[5] session 1 left no notes: new session with its question")

        # We return only the first message of history (history[:1]) and no options ({}).
        return history[:1], {}

    #   Good practice: name the changed files when you resume a session after code changed, so the model reads them again; if much changed, start fresh from saved notes.

    #   Bad practice: resuming without a word about the changes: the old tool results still show the old code, and the model treats them as current.

    # Step 5:

    # pad.changed() lists the files read in session 1 that are different now, or gone.
    changed = pad.changed()

    # news names the changed files, so a resumed session reads just those again, not the whole project; with no changes it is empty ("").
    news = f"These files changed since you read them: {', '.join(changed)}. Read them again. " if changed else ""

    # ask is the new user message: the news, then the question whether the plan still holds.
    ask = {"role": "user", "content": news + "Does the plan still hold? Answer in two sentences."}

    # Half the files read (pad.seen) is this project's rule of thumb: if at most half changed, we resume the same session.
    if 2 * len(changed) <= len(pad.seen):
        # We log how many files changed, which ones, and that the session resumes.
        log(f"[5] {len(changed)} of {len(pad.seen)} files changed ({', '.join(changed) or 'none'}): resume")

        # We return the whole history with ask added at the end (`*` lays the list out item by item), and the SDK option "resume".
        return [*history, ask], {"resume": "<session_id>"}

    # More changed, so we log that a new session starts from NOTES.md.
    log(f"[5] {len(changed)} of {len(pad.seen)} files changed: new session from {NOTES}")

    # A new conversation: one message with the text of NOTES.md (the plan and findings) and the same question, and no options.
    return [{"role": "user", "content": pad.ws.text(NOTES) + "\n\n" + ask["content"]}], {}


#   Good practice: fork the session (fork_session in the Agent SDK) once per idea, so each starts from the same findings and neither answer can colour the other.

#   Bad practice: asking about both ideas one after the other in one conversation: the first answer stays in the context and shapes the second.

# We define fork(): it asks about one idea in a copy of the conversation, and returns the answer as text (-> str).
def fork(client, history: list, pad: Scratchpad, idea: str) -> str:
    # Step 6:

    # An f-string puts the idea into the question: its main risk, in one sentence.
    question = f"Consider this approach only: {idea}. Its main risk, in one sentence?"

    # branch is a new list: the whole history (`*` lays it out item by item) and the question; history itself stays unchanged.
    branch = [*history, {"role": "user", "content": question}]

    # A fork gets only Read and Grep from pad.functions(), so it may look at the code but not change the shared plan (the braces are a short for loop).
    looking = {name: pad.functions()[name] for name in ("Read", "Grep")}

    # run_agent() in agent/loop.py runs the model on branch with the same SYSTEM prompt and only the read-only tools (READ_ONLY), and returns its answer.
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
