"""
The long claim: resume it, start fresh, or fork it.

The investigation runs over several days in a saved session.
  - Each day code checks which documents were replaced since.
  - That decides how the session goes on.

Run:
  python -m sessions.long_claim          scripted replies, no key needed
  python -m sessions.long_claim --live   real Claude (key in .env)
  (the same with the Agent SDK: python -m sessions.sdk_sessions)
"""

from __future__ import annotations

from functools import partial

from backend import claim_folder, store
from loop.agent_loop import Run, quiet, run_agent
from sessions.saved_sessions import SavedSessions, Session
from sessions.summary import fresh_from
from sessions.way_on import FRESH, NAME_CHANGES, in_claude_code, replaced_since, way_on
from tools import folder_tools
from tools.claim_tools import fail, ok, read_result
from tools.folder_tools import SUBJECTS, WAYS

NAME = "cl-313"
SYSTEM = """You look into one claim for Brightwater Insurance, a small insurer for homes and shops. It takes several days. Dana \
Cole, the claims manager, asks for one thing at a time: do what the last message asks, and no more.

Take every number from the documents, never from memory. When a message says that a document was replaced, its old text \
no longer counts, and neither does anything you worked out from it.

End with an answer in one or two sentences."""
START = f"New claim {claim_folder.CLAIM_ID}. Read the whole folder ({', '.join(claim_folder.NAMES)}) and save a finding on every subject."


def replaced_note(names: list[str]) -> str:
    return f"Replaced: {', '.join(names)}. Read the new version, and save every finding again that rests on it."


def settle(way: str) -> str:
    return f"Work out one settlement: {way}. Leave other ways out of it."


class Unfinished(Exception):
    """A run that ended without a result. Its session is not saved, and a person goes on."""


class LongClaim:
    """One claim over several days. Between two messages, all that is left of a session is what SavedSessions holds."""

    def __init__(self, client, log=quiet):
        self.client, self.log = client, log
        self.saved = SavedSessions()
        self.read: list[str] = []  # the documents that were read in the last run

    def run(self, session: Session, message: str) -> Run:
        """One message of ours, up to Claude's answer.

        SYSTEM and the tools are the same for every session:
        the saved messages belong to them.
        A run that breaks off is not saved; the session stays as it was.
        """
        self.read = []
        run = run_agent(self.client, message, system=SYSTEM, tools=folder_tools.TOOLS,
                        call_tool=partial(self.run_tool, session), history=session.messages)
        if not run.finished:
            raise Unfinished(run.stopped_by)
        session.messages = run.messages
        self.saved.save(session)
        return run

    def run_tool(self, session: Session, name: str, args: dict) -> dict:
        if name == "save_findings":
            return self.keep(session, args)
        if name == "propose_settlement" and (old := self.out_of_date(session)):
            return fail(f"Nothing was filed. Replaced since you read it: {', '.join(old)}. Read it again first.")
        result = folder_tools.call_tool(name, args, session.name)
        if name == "read_document" and not result["isError"]:
            document = read_result(result["content"])
            session.has_read(document["document"], document["version"])
            self.read.append(document["document"])
        return result

    def out_of_date(self, session: Session) -> list[str]:
        return replaced_since(session)

    def keep(self, session: Session, args: dict) -> dict:
        """Save findings, all of one call or none. One that rests on a document this session doesn't know is refused."""
        try:
            new = dict(folder_tools.finding(entry) for entry in args["findings"])
            if unread := sorted({d for f in new.values() for d in f["documents"]} - set(session.versions)):
                raise ValueError(f"this session has not read {', '.join(unread)}")
        except KeyError as missing:
            return fail(f"Nothing was saved. The input has no {missing}")
        except (TypeError, ValueError) as problem:
            return fail(f"Nothing was saved: {problem}")
        session.findings |= new
        return ok({"saved": [*new], "still_open": [about for about in SUBJECTS if about not in session.findings]})

    def start(self, name: str = NAME) -> Session:
        session = Session(self.saved.free_name(name))
        self.run(session, START)
        self.log(f"[1] saved as {session.name}: {len(session.messages)} messages, {len(session.versions)} documents, {len(session.findings)} findings")
        return session

    # We define up_to_date(): it returns the session to go on with (-> Session), after code has looked at what was replaced since it was saved.
    def up_to_date(self, name: str, compare: bool = False) -> Session:
        # We load a new copy of the saved session with self.saved.load(name).
        session = self.saved.load(name)

        # We let way_on(session, compare) choose in code how to go on, from the documents replaced since.
        way = way_on(session, compare)

        # If documents were replaced, an f-string says how many findings rest on them ('it' or 'them' by `if ... else`); otherwise rest is an empty text.
        rest = f", {len(way.shaky)} of {len(session.findings)} findings rest on {'it' if len(way.replaced) == 1 else 'them'}" if way.replaced else ""

        # We log how many documents were replaced, the findings that rest on them, and the way chosen.
        self.log(f"[2] {len(way.replaced)} of {len(session.versions)} documents replaced{rest}: {way.way}")

        # We log the same choice as a Claude Code command, written by in_claude_code(way, name).
        self.log(f"    Claude Code: {in_claude_code(way, name)}")

        # We keep the findings as they are now, to show later what changed.
        before = session.findings

        # If the way is FRESH, we start a new session from a summary and run it.
        if way.way == FRESH:
            # fresh_from() gives a new session, under a name no session has yet (free_name), and its first message: the summary.
            session, message = fresh_from(session, self.saved.free_name(f"{name}-fresh"), way.replaced)

            # We log that the new session has no old message but a summary, how many findings hold, how many are open and how many new texts it gets.
            self.log(f"[4] {session.name}: no old message, but a summary. {len(session.findings)} findings hold, "
                     f"{len(SUBJECTS) - len(session.findings)} are open, {len(way.replaced)} new texts")

            # We run the new session on the summary with run(session, message).
            self.run(session, message)

            # We log which documents the model read by itself, or 'nothing'.
            self.log(f"[4] read by itself: {', '.join(self.read) or 'nothing'}")

        # If the way is NAME_CHANGES, we resume the session and name what was replaced.
        elif way.way == NAME_CHANGES:
            #   Good practice: when you resume after files changed, name the changed files in your next message, because the resumed conversation still holds what they said before.

            #   Bad practice: a vague "read it again if anything has changed": the model isn't told which files changed, and the second old version read nothing again.

            # Step 5:

            # We resume the session with a message from replaced_note() that names every replaced document.
            self.run(session, replaced_note(way.replaced))

            # We log what was named and what the model read again.
            self.log(f"[5] named: {', '.join(way.replaced)}; read again: {', '.join(self.read) or 'nothing'}")

        # We go through every subject the claim needs a finding on.
        for about in SUBJECTS:
            # We read what the finding said before and says now, or "open" when there is none (get() with a default).
            was, now = (found.get(about, {}).get("says", "open") for found in (before, session.findings))

            # If it changed, we log the subject with its old and new finding.
            if was != now:
                self.log(f"      {about}: {was} -> {now}")

        # If replaced_since(session) still lists documents (`:=` names the list as it tests it), the model has not read them again, so we raise Unfinished: its word that it has would not count.
        if left := replaced_since(session):
            raise Unfinished(f"{', '.join(left)} not read again")

        # We return the session, now up to date.
        return session

    # We define ask(): it answers a question about the claim, as text (-> str); most of the time nothing has changed, and the answer is in the conversation.
    def ask(self, name: str, question: str) -> str:
        # We get the session to go on with from up_to_date(name), which looks at the replaced documents first.
        session = self.up_to_date(name)

        #   Good practice: resume a named session (claude --resume <name>) when nothing it read has changed, so every detail comes back, even ones never saved as findings.

        #   Bad practice: starting a new session for every follow-up question: the model has to read everything again, and details never saved as findings are lost.

        # Step 3:

        # We count the saved messages that were loaded.
        loaded = len(session.messages)

        # run(session, message) sends the saved messages with the question as the next one, then saves the session again.
        run = self.run(session, question)

        # We log how many messages were loaded, that one question was added, and what was read again.
        self.log(f"[3] {loaded} messages loaded, 1 question added, read again: {', '.join(self.read) or 'nothing'}")

        # If the run ends with no answer (strip() removes the spaces), we raise Unfinished, so a person goes on.
        if not run.answer.strip():
            raise Unfinished("no answer")

        # We return the answer.
        return run.answer

    def compare(self, name: str) -> list[dict]:
        """Every way to settle the claim, each worked out in a fork of its own. Returns what was filed."""
        session, filed = self.up_to_date(name, compare=True), []
        for way in WAYS:
            branch = self.saved.fork(session.name, f"{session.name}-{way}")
            self.log(f"[6] {branch.name}: a copy of {len(branch.messages)} messages")
            self.run(branch, settle(way))
            found = [p for p in store.PROPOSALS if (p["session"], p["way"]) == (branch.name, way)]
            if not found:
                raise Unfinished(f"no settlement for {way}")
            filed.append(found[-1])
            self.log(f"      ${found[-1]['machine']:,.2f} + {found[-1]['days']} days x ${claim_folder.STANDSTILL:,.2f} = ${found[-1]['total']:,.2f}")
        self.log(f"[6] {session.name} still has {len(self.saved.load(session.name).messages)} messages")
        return filed


def as_words(proposals: list[dict]) -> str:
    return " or ".join(f"{p['way']} ${p['total']:,.2f}" for p in proposals) or "no settlement"


def main() -> None:
    import textwrap

    from claude_env import LIVE, get_client
    from demo.claim_days import QUESTION, SCRIPT
    from explain import explained
    from sessions import old_desk

    say = explained({
        1: "The API keeps nothing, so our code saves the conversation, and beside it the version of each document.",
        2: "Before the first message of a day, code compares the versions. Claude can't see that one was replaced.",
        3: "All it has read is still true, so the question only joins the end. No detail is lost, nothing has to be read twice.",
        4: "Most of it is out of date. The new conversation gets what still holds and the new texts, no old ones.",
        5: "Only a part was replaced. The message names it, so that Claude can read it again and keep the rest.",
        6: "Two copies of one conversation. Each works out one settlement and never sees the other one.",
    })
    client = get_client(SCRIPT)
    claim = store.claim(claim_folder.CLAIM_ID)
    print(f"{claim['claim_id']}: {claim['what']}\n  {claim['customer']} asks for ${claim['amount']:,.2f}\n"
          f"  Monday     {len(claim_folder.NAMES)} documents: {', '.join(claim_folder.NAMES)}\n"
          "             (QUOTE: the price of the repair, OFFER: the price of a new press)")
    for day, names in claim_folder.NEWS.items():
        print(f"  {day:<10} replaced: {', '.join(names)}")

    if not LIVE:  # the problem first: the desk as it was, on scripted replies
        print("\nBEFORE: one conversation for everything")
        for mistake, version in (("Wednesday, resumed as if nothing had happened:", old_desk.just_resume),
                                 ("resumed with \"read it again if it has changed\", which Claude can't see:", old_desk.leave_it_to_claude),
                                 ("Thursday, two settlements one after the other:", old_desk.one_after_the_other)):
            store.reset()
            print(f"  {mistake}\n    {version(client)}\n    result: {as_words(store.PROPOSALS)}")

    store.reset()
    print("\nAFTER: first look at what was replaced, then choose")
    desk = LongClaim(client, log=say)
    try:
        print("\nMonday, a new session")
        name = desk.start().name
        print(f"\nMonday afternoon: \"{QUESTION}\"")
        print(textwrap.fill(desk.ask(name, QUESTION), 58, initial_indent="    Claude: ", subsequent_indent="      "))
        for day in claim_folder.NEWS:
            print(f"\n{day} morning: {len(claim_folder.new_day(day))} replaced")
            name = desk.up_to_date(name).name
        print("\nThursday afternoon: repair the press, or replace it?")
        store.hand_over(claim["claim_id"], as_words(desk.compare(name)))
    except Unfinished as problem:
        store.hand_over(claim["claim_id"], f"unfinished: {problem}")
    print(f"    result: {store.outcome(claim['claim_id'])}")


if __name__ == "__main__":
    main()
