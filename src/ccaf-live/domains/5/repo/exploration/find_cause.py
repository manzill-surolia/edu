"""Exploring a code base: notes in a file, the reading in subagents.

A coordinator asks questions; an explorer reads the code for each one.
  - Findings go into notes on disk the moment they are made.
  - An answer is accepted only when every file it names has a finding.

Run:
  python -m exploration.find_cause          scripted replies, no key
  python -m exploration.find_cause --live   real Claude (key in .env)
"""

from __future__ import annotations

import re
from pathlib import Path

from agent.loop import as_text, run_agent
from context.case_facts import quiet
from errors.error_form import one_line
from exploration.explorer import explore
from exploration.manifest import Manifest
from tools.bank_tools import fail
from tools.code_tools import EXPLORE, CodeFolder

MOST_EXPLORERS = 8  # for one question of ours
STATE = "exploration-state"  # the folder for manifest.json and findings.md, beside the code

COORDINATOR = """You find out why the core system of Reedmoor Bank, a small bank, did something. The system is called CORE2. You don't read \
its code yourself. Send explorers with one narrow question each, and go on from what they find.

The message starts with the notes. Code has compared every finding in them with its file, so don't ask for it again. Ask for what is \
not answered, for files that have changed or are new, and for what is still missing.

When the notes explain the case, answer in at most five short sentences and name the file of every cause. Never write what such \
systems usually do."""


class Exploration:
    """One case, over any number of processes and days. Everything that has to last stands in `folder`."""

    def __init__(self, client, code: CodeFolder, folder: Path, log=quiet):
        self.client, self.log = client, log
        self.manifest = Manifest(folder, code)
        self.sent = self.longest = 0  # explorers for this question; characters in the coordinator's longest request

    def call_tool(self, name: str, args: dict) -> dict:
        question = args.get("question")
        if name != "explore" or not isinstance(question, str) or not question.strip():
            return fail("Use explore with one question.")
        if self.sent == MOST_EXPLORERS:
            return fail(f"{MOST_EXPLORERS} explorers were sent. Answer with what the notes have, and say what is missing.")
        self.sent += 1
        return explore(self.client, self.manifest, one_line(question), self.log)

    def problem(self, answer: str) -> str:
        """What is wrong with an answer, or ''."""
        noted = [f"/{f['file']}" for f in self.manifest.findings]
        named = {f"/{name.strip('/')}" for name in re.findall(r"[\w/]+\.py\b", answer)}  # /double.py is /orders/double.py
        unknown = sorted(name[1:] for name in named if not any(file.endswith(name) or name.endswith(file) for file in noted))
        return f"no finding about {', '.join(unknown)}" if unknown else "" if named else "it names no file"

    # ask(): asks one question of ours in a new conversation that starts with the notes of manifest.json; main() calls it, also in a new process after a lost connection.
    #   def ask(...)   makes a function with this name
    #   self           the Exploration object it works on
    #   question: str  input: the question we want answered
    #   -> str         returns the coordinator's answer, as a text
    def ask(self, question: str) -> str:
        # We give self.manifest a short name, and start counting explorers.
        #   manifest, self.sent = A, B  fills two names at once
        #   self.manifest               A: the notes of this exploration
        #   0                           B: no explorer sent so far
        manifest, self.sent = self.manifest, 0

        # If manifest.json is there, an earlier run left notes, which the coordinator loads on resume: Manifest() has read them (manifest.json and findings.md are the structured agent state exports).
        if manifest.path.is_file():
            # We count the questions that have an answer.
            #   for q in manifest.questions  goes through the questions
            #   q["answer"]                  its answer; '' means not yet
            #   bool(...)                    True with an answer, else False
            #   sum(...)                     adds them up: True counts as 1
            answered = sum(bool(q["answer"]) for q in manifest.questions)

            # We log how many questions are answered and not, and how many findings there are.
            self.log(f"[5] manifest.json: {answered} answered, {len(manifest.questions) - answered} not, {len(manifest.findings)} findings")

            # We remember how many findings there were before.
            before = len(manifest.findings)

            # manifest.drop_changed() (Step 7) takes out what rests on files that have changed.
            #   changed, findings, answers = ...  fills three names with the
            #                                     three values it returns
            #   changed                           the changed files, a list
            #   findings                          how many findings went
            #   answers                           how many answers went
            changed, findings, answers = manifest.drop_changed()

            # If any file changed, we log which, and what was taken out.
            #   ', '.join(changed)  the files as one text, ", " between them
            if changed:
                self.log(f"[7] changed: {', '.join(changed)}. Taken out: {findings} of {before} findings, {answers} of {answered} answers")

        # The first message is the notes, then the case: here code injects into agent prompts what the manifest holds.
        #   message, history = A, B  fills two names at once, in this order
        #   f"{manifest.text()}..."  A: the notes, an empty line, the words
        #                            THE CASE, then the question
        #   []                       B: an empty list, no messages so far
        message, history = f"{manifest.text()}\n\nTHE CASE\n{question}", []

        # The coordinator gets two tries at most (`_` because the count itself is not needed).
        for _ in range(2):
            # run_agent() is the coordinator's conversation with the model.
            #   message                   the notes and the case, or why the
            #                             last answer didn't pass
            #   system=COORDINATOR        the coordinator's instructions
            #   tools=[EXPLORE]           a list with its one tool, explore
            #   call_tool=self.call_tool  the function that sends explorers
            #                             (no () behind it: we pass it on)
            #   history=history           the messages so far; [] at first
            run = run_agent(self.client, message, system=COORDINATOR, tools=[EXPLORE], call_tool=self.call_tool, history=history)

            # We keep in self.longest the size of the longest request that the coordinator was sent.
            #   run.messages[:-1]         a slice: all messages but the last
            #   A if run.finished else B  without the answer when there is
            #                             one, else all the messages
            #   as_text(...)              writes those messages as one text
            #   len(...)                  how many characters it has
            #   max(self.longest, ...)    the bigger one: the record or this
            self.longest = max(self.longest, len(as_text(run.messages[:-1] if run.finished else run.messages)))

            # If the run broke off, we return what it says (its answer says why).
            if not run.finished:
                return run.answer

            #   Good practice: check the model's final answer in code against the saved findings, and send it back once with the reason when a file it names has no proof.

            #   Bad practice: accepting a fluent general answer as the cause: it may describe how such systems usually work rather than this code, and nothing proves it.

            # Step 6:

            # self.problem() checks that every file the answer names has a finding in the notes; it returns what is wrong, or ''.
            wrong = self.problem(run.answer)

            # We log whether the answer was accepted, and if not, why.
            #   A if wrong else B         A when wrong holds a reason
            #   'NOT accepted: ' + wrong  A: these words, then the reason
            #   'accepted: every ...'     B: the words for a proved answer
            self.log(f"[6] answer {'NOT accepted: ' + wrong if wrong else 'accepted: every file it names has a finding'}")

            # An accepted answer ends the question: manifest.finish() drops what is still open, since it was not needed.
            if not wrong:
                # manifest.finish() drops the questions still open and saves the notes.
                manifest.finish()

                # We return the accepted answer.
                return run.answer

            # A rejected answer goes back in the same conversation, with the reason.
            #   message, history = A, B  fills two names for the next try
            #   f"Your answer was ..."   A: the next message with the reason
            #   run.messages             B: the whole conversation so far
            message, history = f"Your answer was not accepted: {wrong}. Use only the findings, or send another explorer.", run.messages

        # Not accepted twice: the answer comes back marked [not proved], so the reader knows.
        return f"[not proved: {wrong}] {run.answer}"


def main() -> None:
    import shutil
    import tempfile
    import textwrap

    from backend import core2_copy
    from claude_env import LIVE, get_client
    from demo.double_order import CLOSE, CRASH, MARKS, NEXT_DAY, QUESTIONS, SCRIPT, WHY
    from exploration.old_session import old_session
    from explain import explained

    say = explained({
        1: "All that was read stays in the conversation. The findings end up in its middle.",
        2: "An explorer starts empty, so the notes stand in front of its question.",
        3: "A finding is written down at once, and only with a line that is really in the file.",
        4: "The files stay in the explorer's conversation. Only its answer goes up.",
        5: "A new process loads what the last one has written, and asks only for the rest.",
        6: "Every file in the answer needs a finding. So a general answer can't pass.",
        7: "Code finds the files that have changed, and takes out what rests on them.",
    })

    def show(words: str) -> None:
        print(textwrap.fill(words, 56, initial_indent="  ", subsequent_indent="  "))

    def named(answer: str) -> str:
        return f"files of the cause that it names: {sum(file in answer for file in core2_copy.CAUSE)} of {len(core2_copy.CAUSE)}"

    def old_way(work: Path) -> None:
        print(f"\nBEFORE: one long session\n(scripted Claude skims all but the first and last {CLOSE:,} characters)")
        code = core2_copy.copy_to(work)
        answer, session = old_session(get_client(SCRIPT), CodeFolder(code), [*QUESTIONS, WHY], MARKS, say)
        show(answer)
        print(f"  {named(answer)}")
        changed = core2_copy.work_at_night(code)
        show(f"Resumed the next morning, would it accept one today? {session.ask(NEXT_DAY)}")
        print(f"Wrong: the first answer is only general, and the second\nrests on {changed[0]} as it was before the night.")

    def first_day(work: Path) -> None:
        exploration = Exploration(get_client(CRASH), CodeFolder(core2_copy.copy_to(work)), work / STATE, say)
        try:
            answer = exploration.ask(WHY)
        except ConnectionError as lost:
            print(f"{lost}. The process ends, and with it all\nconversations. A new one starts, and it finds these notes:")
            exploration = Exploration(get_client(SCRIPT), CodeFolder(work / "core2"), work / STATE, say)
            print(textwrap.indent(exploration.manifest.text(), "  | "))
            answer = exploration.ask(WHY)
        show(answer)
        print(f"  {named(answer)}\n  the coordinator's longest request: {exploration.longest:,} characters")
        print(f"CORE2 itself, run with both orders: {core2_copy.replay(work / 'core2')}")

    def next_morning(work: Path) -> None:
        core2_copy.work_at_night(work / "core2")
        print("\nThe next morning: would it accept such an order today?")
        show(Exploration(get_client(SCRIPT), CodeFolder(work / "core2"), work / STATE, say).ask(NEXT_DAY))
        print(f"CORE2 itself, run with both orders: {core2_copy.replay(work / 'core2')}")

    print("The rent was paid twice: SO-14 and SO-15 are the same order.\nWhy did the bank's system CORE2 accept SO-15?")
    if LIVE:
        import anthropic

        work = Path(__file__).resolve().parents[1] / "exploration-work"  # it stays when a run breaks off
        try:
            if not core2_copy.was_changed(core2_copy.copy_to(work)):
                first_day(work)
            next_morning(work)
        except (anthropic.APIError, KeyboardInterrupt) as stop:
            print(f"[stopped: {str(stop) or 'Ctrl+C'}] Run it again: it goes on from the notes in {work.name}/")
            return
        shutil.rmtree(work)
        return

    with tempfile.TemporaryDirectory() as folder:
        old_way(Path(folder))
    print("\nAFTER: a coordinator, its explorers, and notes in a file")
    with tempfile.TemporaryDirectory() as folder:
        first_day(Path(folder))
        next_morning(Path(folder))


if __name__ == "__main__":
    main()
