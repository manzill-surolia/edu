"""The exploration as it was: one long session that reads everything.

It runs with scripted replies only. The tools are the same as today.
  - But every file and every search stays in the conversation.
  - The findings stand nowhere else.
  - Nobody looks at what has changed since.
"""

from __future__ import annotations

from agent.loop import as_text, run_agent
from context.case_facts import quiet
from tools.code_tools import LOOK, CodeFolder

# An order to stick to this code. It doesn't help:
# it doesn't bring a finding back from the middle.
OLD = """You answer questions about the code of CORE2, the core system of Reedmoor Bank, a small bank. Use the tools. Answer only from this \
code, never from what such systems usually do."""


class OldSession:
    def __init__(self, client, code: CodeFolder):
        self.client, self.code = client, code
        self.history: list[dict] = []

    def ask(self, question: str) -> str:
        run = run_agent(self.client, question, system=OLD, tools=LOOK, call_tool=self.code.call_tool, history=self.history)
        self.history = run.messages
        return run.answer


def old_session(client, code: CodeFolder, questions: list[str], marks: dict[str, str], log=quiet) -> tuple[str, OldSession]:
    """Ask one question after the other. marks: a line of code that explains the case -> its file."""
    session = OldSession(client, code)
    for question in questions:
        answer = session.ask(question)
    # Step 1: The old way shows context degradation in extended sessions: one long session reads everything itself.
    #
    #   In one long session every file that was read stays in the conversation. After a few questions, the three lines that explain the double rent stand in the middle of a long request, and the answer can fall back on "typical patterns" ("in systems like this, a double order usually comes from...") rather than specific classes discovered earlier.
    #
    #   Good practice: split a long code investigation into short subagent tasks, because in one long conversation key lines get buried and Claude falls back on typical patterns.
    #   Bad practice: one long session that reads every file itself, as old_session.py does: the lines that explain the bug end up deep in the middle of a huge request.
    #
    #   There is no fix in this step: it only shows the problem, and Steps 2 to 7 are the fix. old_session(client, code, questions, marks, log) asks one question after the other in one conversation, then shows where those lines stand.
    # as_text(session.history[:-1]) is the last request as it was sent: every file and search of every question so far.
    sent = as_text(session.history[:-1])
    log(f"[1] the last request holds {len(sent):,} characters")
    # sent.index(line) finds where each line of marks, the lines that explain the case, now stands in that request.
    log(f"[1] the lines that explain it stand at character {', '.join(f'{sent.index(line):,}' for line in marks if line in sent)}")
    return answer, session
