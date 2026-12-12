"""5C.01 · The Scratchpad Pattern — A Durable Memory Slot

Problem: A task often spans several sessions, and each new conversation starts
empty. Session 2 doesn't know what session 1 decided, ruled out or named, so it
starts the work over or repeats a dead end (here: pandas, which ran out of memory
on 2 GB files).

Solution: A scratchpad is a small file the harness owns: decisions, dead ends,
naming conventions and task state. It is read at session start and written at
session end. Session 1 starts a task and ends by asking Claude for an updated
scratchpad, through a schema, and the harness writes it to the file. Session 2 is
a brand-new conversation that opens with the scratchpad, so it continues the work
rather than starting over or repeating a dead end.

Flow:
  Session start: read the scratchpad file -> paste it into the first turn
  Work:          send the next step -> Claude replies ↺
  Session end:   Claude fills the schema -> harness rewrites the file
  Two sessions:  session 1 starts empty -> session 2 resumes from the file

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses Claude's scratchpad update; tempfile and Path give
# the scratchpad file a place on disk.
import json
import tempfile
from pathlib import Path

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The scratchpad is a file outside any conversation, so it outlives each session.
# Both sessions share the same system prompt.
SCRATCHPAD = Path(tempfile.gettempdir()) / "ccaf_5c01_scratchpad.md"
SYSTEM = "You are a senior engineer pairing on an inventory service. Be concise."

# The update schema: one list of short entries per scratchpad section.
LIST = {"type": "array", "items": {"type": "string"}}  # one string per entry
SCHEMA = {
    "type": "object",
    "properties": {"decisions": LIST, "dead_ends": LIST, "naming": LIST,  # what holds
                   "done": LIST, "next_steps": LIST},  # where the task stands
    "required": ["decisions", "dead_ends", "naming", "done", "next_steps"],  # all five
    "additionalProperties": False,  # nothing outside the five sections
}


# Reads the scratchpad, or returns "" when there is none yet (before session 1).
def read_scratchpad() -> str:
    return SCRATCHPAD.read_text(encoding="utf-8") if SCRATCHPAD.exists() else ""


# Writes Claude's update as Markdown, one ## section per schema key. Claude proposes
# the content; the harness owns the file and its layout.
def write_scratchpad(state: dict) -> None:
    # Section heading in the file -> key in Claude's update.
    sections = {"Decisions": "decisions", "Dead ends (don't retry)": "dead_ends",
                "Naming conventions": "naming", "Done": "done",
                "Next steps": "next_steps"}
    # Overwrite the whole file: each heading, then one "- item" line per entry.
    SCRATCHPAD.write_text("".join(
        f"## {title}\n" + "".join(f"- {item}\n" for item in state[key])
        for title, key in sections.items()), encoding="utf-8")


# One user turn and Claude's reply, both kept in the history. With a schema, the
# reply is JSON that matches it (used for the end-of-session update).
def turn(messages: list, text: str, schema: dict | None = None) -> str:
    messages.append({"role": "user", "content": text})  # the user's turn joins the history
    # Structured output only when a schema is given; ordinary turns are free text.
    fmt = {"format": {"type": "json_schema", "schema": schema}} if schema else {}
    # Send the whole history: within a session, the conversation is the memory.
    response = client.messages.create(model=MODEL, max_tokens=8000, system=SYSTEM,
                                      output_config={"effort": "low", **fmt},
                                      messages=messages)
    # A cut-off reply would give a broken update, so stop here instead.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    # Keep Claude's turn in the history, and return its text.
    messages.append({"role": "assistant", "content": response.content})
    return "".join(b.text for b in response.content if b.type == "text")


# One session: a new conversation that opens with the scratchpad, works through the
# steps, then has Claude update the scratchpad before it ends.
def session(work: list[str]) -> None:
    messages = []  # a new conversation: only the file carries over
    pad = read_scratchpad()  # Step 1: READ AT SESSION START
    # Step 2: the scratchpad goes into the first turn, or a note that there is none yet.
    opening = (f"<scratchpad>\n{pad}</scratchpad>\nContinue from the scratchpad. "
               if pad else "There is no scratchpad yet: this is the first session. ")
    # Steps 3-4: send each work step (the first one carries the opening) ↺.
    for i, step in enumerate(work):
        reply = turn(messages, (opening if i == 0 else "") + step)
        print(f"> {step}\n< {reply[:300]}\n")
    # Step 5 - WRITE AT SESSION END: Claude distils the session; the harness owns the file.
    state = json.loads(turn(messages, "The session is ending. Update the scratchpad: "
                            "keep earlier entries that still hold, add what we "
                            "decided, ruled out, named, finished and what comes next.",
                            SCHEMA))  # the reply must match the schema
    write_scratchpad(state)  # Step 6: the harness rewrites the file


# Demo: session 1 starts from nothing; session 2 is a new conversation that has
# only the scratchpad to go on.
if __name__ == "__main__":
    SCRATCHPAD.unlink(missing_ok=True)  # Step 7: session 1 starts with no scratchpad
    print("=== Session 1")
    # Session 1: design a CSV import, rule out pandas and name the module.
    session(["We need a CSV import for stock levels. Propose a design in 5 bullets.",
             "We tried pandas last month: 2 GB files ran out of memory. Use the "  # dead end
             "standard csv module, streaming. Name the module stock_import.",
             "Write the function signatures only, no bodies."])
    # Show what session 1 left behind for the next session.
    print(f"--- {SCRATCHPAD}\n{read_scratchpad()}")
    # Step 8: session 2 is a new conversation; only the file links it to session 1.
    print("=== Session 2 (new conversation)")
    session(["What should we do first today, and what must we avoid?"])
    print(f"--- {SCRATCHPAD}\n{read_scratchpad()}")  # the scratchpad after session 2
