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


# old_session(): asks one question after the other, in one long session.
#   def old_session(...)       makes a function with this name
#   client                     the connection to the model
#   code: CodeFolder           input: the code base that the tools read
#   questions: list[str]       input: the questions, in order
#   marks: list[str]           input: the lines of code that explain the
#                              case, three of them
#   log=quiet                  where the log goes; quiet writes it nowhere
#   -> tuple[str, OldSession]  returns two things: the last answer, and
#                              the session, to ask it more later
def old_session(client, code: CodeFolder, questions: list[str], marks: list[str], log=quiet) -> tuple[str, OldSession]:
    # OldSession(client, code) makes the session: one history that every question is added to.
    session = OldSession(client, code)

    # We ask the questions one by one; after the loop, answer holds the answer to the last one.
    for question in questions:
        answer = session.ask(question)

    #   Good practice: split a long code investigation into short subagent tasks, because in one long conversation key lines get buried and the model falls back on typical patterns.

    #   Bad practice: one long session that reads every file itself, as old_session.py does: the lines that explain the bug end up deep in the middle of a huge request.

    # Step 1:

    # The last request as one text: all that the model had to read for its last answer.
    #   session.history  every message of the session, in order
    #   [:-1]            a slice: all of them but the last one, the answer
    #   as_text(...)     writes those messages as one text
    sent = as_text(session.history[:-1])

    # We log how long that request is.
    #   len(sent)  how many characters it has
    #   :,         writes the number with commas: 7,545
    log(f"[1] the last request holds {len(sent):,} characters")

    # We start an empty list for where the lines that explain the case stand in that request.
    places = []

    # We go through marks, the three lines of code that explain the case.
    for line in marks:
        # If the request holds the line, append() adds its place: sent.index(line) counts the characters in front of it, and :, writes that number with commas: 2,616.
        if line in sent:
            places.append(f"{sent.index(line):,}")

    # join() puts ", " between the places, as one text.
    places_text = ", ".join(places)

    # We log where the lines that explain the case stand in the request.
    log(f"[1] the lines that explain it stand at character {places_text}")

    # We return two things at once: the last answer, and the session.
    return answer, session
