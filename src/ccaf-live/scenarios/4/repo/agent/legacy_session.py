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

# code_map(): writes a short map of the copy: each shop module, how many modules depend on it, and whether it has tests.
#   def code_map(...)  makes a function with this name; main() runs it
#                      before session 1, and so do the tests
#   ws: CodingTools    input: the throwaway copy of legacy/depot/
#   -> str             returns the map, one line per module:
#                      "shop.pricing  5 depend on it, has tests"
def code_map(ws: CodingTools) -> str:
    # Step 1:

    # modules(ws.root) from mcp_server/code_index.py lists every module and the project modules it imports; we keep them as {module: uses} (the braces are a short for loop).
    #   modules(ws.root)        one dict per module: {"module": ...,
    #                           "uses": [...]}
    #   m["module"]: m["uses"]  the module's name leads to its imports
    listing = {m["module"]: m["uses"] for m in modules(ws.root)}

    # We start an empty dict: each shop module will lead to the set of modules that depend on it.
    used_by = {}

    # We go through the modules of listing, in its order.
    for name in listing:
        # If the module's name starts with "shop." (startswith), its set starts with only the module itself; the modules that depend on it are added below.
        if name.startswith("shop."):
            used_by[name] = {name}

    # We repeat once per module, which is enough for the longest chain of imports, so modules that depend on it only indirectly count too.
    for _ in listing:
        # We go through each module's set of dependents (used_by.values()).
        for group in used_by.values():
            # We start an empty set for the modules that import something in this group.
            importers = set()

            # We go through every module with the modules it imports (listing.items()).
            for module, uses in listing.items():
                # If the module imports something in the group (`group & set(uses)`, what they share, is not empty) and it is not tests, it depends on the group; tests doesn't count.
                if group & set(uses) and module != "tests":
                    importers.add(module)

            # We add (`|=`) those modules to the group, only once all of them are found, so this round looks at the group as it was.
            group |= importers

    # sorted() puts the modules with the most dependents first, and same counts in name order.
    #   key=lambda name: (...)  sorts each module by the pair it gives
    #   -len(used_by[name])     its dependents, made negative: most first
    #   name                    then its name, for the same count
    ranked = sorted(used_by, key=lambda name: (-len(used_by[name]), name))

    # We start an empty list for the map's lines.
    map_lines = []

    # We go through the modules, most depended on first.
    for name in ranked:
        # The start of the module's line: its name padded to 13 characters, and its dependents without itself: "shop.pricing  5 depend on it".
        #   {name:<13}              the name, padded with spaces to 13
        #   len(used_by[name]) - 1  the modules in its set, minus itself
        line_start = f"{name:<13} {len(used_by[name]) - 1} depend on it"

        # If the old tests import the module (it is in listing["tests"]), its line ends with ", has tests".
        if name in listing["tests"]:
            tests_note = ", has tests"
        else:
            # If not, its line ends there.
            tests_note = ""

        # We add the whole line to map_lines.
        map_lines.append(line_start + tests_note)

    # We return the lines one under another ("\n".join).
    return "\n".join(map_lines)


# pick_up(): decides how session 2 goes on: resume session 1, or start fresh from NOTES.md.
#   def pick_up(...)      makes a function with this name; main() runs it
#                         before session 2, and so do the tests
#   history: list         input: session 1's messages
#   pad: Scratchpad       input: what NOTES.md holds: the plan, the
#                         findings, the files read
#   log=quiet             where the [5] line goes; quiet writes it nowhere
#   -> tuple[list, dict]  returns the messages to send, and the same choice
#                         as Agent SDK options: {"resume": "<session_id>"}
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

    # If files changed, news names them, so a resumed session reads just those again, not the whole project.
    if changed:
        news = f"These files changed since you read them: {', '.join(changed)}. Read them again. "
    else:
        # With no changes, news is empty ("").
        news = ""

    # ask is the new user message: the news, then the question whether the plan still holds.
    ask = {"role": "user", "content": news + "Does the plan still hold? Answer in two sentences."}

    # Half the files read (pad.seen) is this project's rule of thumb: if at most half changed, we resume the same session.
    if 2 * len(changed) <= len(pad.seen):
        # We log how many files changed, which ones, and that the session resumes: "[5] 1 of 3 files changed (shop/pricing.py): resume".
        #   len(changed), len(pad.seen)  the files changed, the files read
        #   ', '.join(changed)           the changed files, with commas
        #   ... or 'none'                'none', when no file changed
        log(f"[5] {len(changed)} of {len(pad.seen)} files changed ({', '.join(changed) or 'none'}): resume")

        # We return the whole history with ask added at the end, and the SDK option "resume".
        #   [*history, ask]             a new list: the history, then ask
        #   {"resume": "<session_id>"}  the Agent SDK option that resumes
        return [*history, ask], {"resume": "<session_id>"}

    # More changed, so we log that a new session starts from NOTES.md.
    log(f"[5] {len(changed)} of {len(pad.seen)} files changed: new session from {NOTES}")

    # A new conversation: one message with the text of NOTES.md (the plan and findings) and the same question, and no options.
    #   pad.ws.text(NOTES)  the text of NOTES.md: the plan, the findings
    #   + ask["content"]    then the news and the question
    #   {}                  no SDK options: a new session
    return [{"role": "user", "content": pad.ws.text(NOTES) + "\n\n" + ask["content"]}], {}


#   Good practice: fork the session (fork_session in the Agent SDK) once per idea, so each starts from the same findings and neither answer can colour the other.

#   Bad practice: asking about both ideas one after the other in one conversation: the first answer stays in the context and shapes the second.

# fork(): asks about one idea in a copy of the conversation.
#   def fork(...)    makes a function with this name; main() runs it once
#                    per idea, and so do the tests
#   client           the connection to the model
#   history: list    input: the conversation so far; it stays unchanged
#   pad: Scratchpad  input: the scratchpad, for its Read and Grep
#   idea: str        input: one idea, "first write tests that record
#                    what the code does today"
#   -> str           returns the model's answer: its main risk
def fork(client, history: list, pad: Scratchpad, idea: str) -> str:
    # Step 6:

    # An f-string puts the idea into the question: its main risk, in one sentence.
    question = f"Consider this approach only: {idea}. Its main risk, in one sentence?"

    # branch is a new list: the whole history (`*` lays it out item by item) and the question; history itself stays unchanged.
    branch = [*history, {"role": "user", "content": question}]

    # A fork gets only Read and Grep from pad.functions(), so it may look at the code but not change the shared plan (the braces are a short for loop).
    #   for name in ("Read", "Grep")  goes through the two tool names
    #   name: pad.functions()[name]   each name leads to its function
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
