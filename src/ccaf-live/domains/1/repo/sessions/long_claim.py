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

    # up_to_date(): checks what was replaced, then gets the session ready.
    #   def up_to_date(...)    makes a function with this name
    #   self                   the LongClaim object it works on
    #   name: str              input: the saved session's name, "cl-313"
    #   compare: bool = False  input: True when forks will compare the
    #                          ways to settle; False when left out
    #   -> Session             returns the session to go on with: the
    #                          same one, or a fresh one
    def up_to_date(self, name: str, compare: bool = False) -> Session:
        # We load a new copy of the saved session with self.saved.load(name).
        session = self.saved.load(name)

        # We let way_on(session, compare) choose in code how to go on, from the documents replaced since.
        way = way_on(session, compare)

        # If any document was replaced, we write a piece of text for the log about the findings that rest on them.
        if way.replaced:
            # If only one document was replaced, we call it "it" in the text.
            if len(way.replaced) == 1:
                it_or_them = "it"
            else:
                # Else more than one was replaced, and we call them "them".
                it_or_them = "them"

            # We write the piece of text with an f-string: ", 4 of 6 findings rest on them".
            #   len(way.shaky)         how many findings rest on them: 4
            #   len(session.findings)  how many findings there are: 6
            #   {it_or_them}           "them", or "it" for one document
            rest = f", {len(way.shaky)} of {len(session.findings)} findings rest on {it_or_them}"
        else:
            # No document was replaced, so we leave the piece of text empty.
            rest = ""

        # We log how many documents were replaced, the findings that rest on them, and the way chosen.
        self.log(f"[2] {len(way.replaced)} of {len(session.versions)} documents replaced{rest}: {way.way}")

        # We log the same choice as a Claude Code command, written by in_claude_code(way, name).
        self.log(f"    Claude Code: {in_claude_code(way, name)}")

        # We keep the findings as they are now, to show later what changed.
        before = session.findings

        # If the way is FRESH, we start a new session from a summary and run it.
        if way.way == FRESH:
            # fresh_from() gives a new session, and its first message: the summary.
            #   session, message = ...     fills two names at once
            #   fresh_from(session, ...)   builds both from the old session
            #   self.saved.free_name(...)  gives a name that no session has
            #   f"{name}-fresh"            the name it tries: "cl-313-fresh"
            #   way.replaced               the replaced documents' names
            session, message = fresh_from(session, self.saved.free_name(f"{name}-fresh"), way.replaced)

            # We log that the new session has no old message but a summary, and three numbers.
            #   len(session.findings)     the findings that still hold: 2
            #   len(SUBJECTS) - len(...)  6 subjects less those: 4 are open
            #   len(way.replaced)         replaced documents: 3 new texts
            self.log(f"[4] {session.name}: no old message, but a summary. {len(session.findings)} findings hold, "
                     f"{len(SUBJECTS) - len(session.findings)} are open, {len(way.replaced)} new texts")

            # We run the new session on the summary with run(session, message).
            self.run(session, message)

            # We log which documents the model read by itself: "POLICY".
            #   self.read             the documents read in this run
            #   ', '.join(self.read)  the names as one text, ", " between
            #   or 'nothing'          'nothing' when it read none
            self.log(f"[4] read by itself: {', '.join(self.read) or 'nothing'}")

        # If the way is NAME_CHANGES, we resume the session and name what was replaced.
        elif way.way == NAME_CHANGES:
            #   Good practice: when you resume after files changed, name the changed files in your next message, because the resumed conversation still holds what they said before.

            #   Bad practice: a vague "read it again if anything has changed": the model isn't told which files changed, and the second old version read nothing again.

            # Step 5:

            # We resume the session with a message that names every replaced document.
            #   self.run(session, ...)       sends it after the saved ones
            #   replaced_note(way.replaced)  writes "Replaced: STATEMENT.
            #                                Read the new version, ..."
            self.run(session, replaced_note(way.replaced))

            # We log what was named and what the model read again.
            #   ', '.join(way.replaced)  the named documents: "STATEMENT"
            #   ', '.join(self.read)     the documents the model read again
            #   or 'nothing'             'nothing' when it read none again
            self.log(f"[5] named: {', '.join(way.replaced)}; read again: {', '.join(self.read) or 'nothing'}")

        # We go through every subject the claim needs a finding on.
        for about in SUBJECTS:
            # What the finding on this subject said before, and what it says now.
            #   was, now = (...)            fills two names, in this order
            #   found.get(about, {})        this subject's finding, or {}
            #   .get("says", "open")        what it says, or "open"
            #   for found in (before, ...)  the old findings, then the new
            was, now = (found.get(about, {}).get("says", "open") for found in (before, session.findings))

            # If it changed, we log the subject with its old and new finding.
            if was != now:
                self.log(f"      {about}: {was} -> {now}")

        # A last check in code, because the model's word that it read them again would not count: with replaced_since(session) we list the documents it still knows in an older version.
        left = replaced_since(session)

        # If that list has anything in it, we raise Unfinished, so a person goes on.
        #   raise Unfinished(...)  stops here, with the reason
        #   ', '.join(left)        the documents' names as one text
        if left:
            raise Unfinished(f"{', '.join(left)} not read again")

        # We return the session, now up to date.
        return session

    # ask(): answers one question about the claim in its saved session.
    #   def ask(...)   makes a function with this name
    #   self           the LongClaim object it works on
    #   name: str      input: the saved session's name, "cl-313"
    #   question: str  input: "Which orders wait for the press?"
    #   -> str         returns the model's answer, as text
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
        #   {loaded}              the number counted above: 6
        #   ', '.join(self.read)  the documents read in this run
        #   or 'nothing'          'nothing' when none was read again
        self.log(f"[3] {loaded} messages loaded, 1 question added, read again: {', '.join(self.read) or 'nothing'}")

        # If the run ends with no answer (strip() removes the spaces), we raise Unfinished, so a person goes on.
        if not run.answer.strip():
            raise Unfinished("no answer")

        # We return the answer.
        return run.answer

    # compare(): works out every way to settle, each in a fork of its own.
    #   def compare(...)  makes a function with this name
    #   self              the LongClaim object it works on
    #   name: str         input: the saved session, "cl-313-fresh": the
    #                     shared analysis baseline that the forks start from
    #   -> list[dict]     returns what was filed: one settlement for each of
    #                     the divergent approaches, repair and replace
    def compare(self, name: str) -> list[dict]:
        # We get the session from up_to_date(), which looks at the replaced documents first; compare=True says that forks will compare the ways.
        session = self.up_to_date(name, compare=True)

        # We start an empty list, for the settlements that are filed.
        filed = []

        # We go through the ways to settle the claim in WAYS: "repair", then "replace".
        for way in WAYS:
            # fork() copies the saved session under a name of its own; the copies are independent branches.
            #   self.saved.fork(A, B)    copies the session saved as A; B is
            #                            the name of the copy
            #   session.name             A: "cl-313-fresh"
            #   f"{session.name}-{way}"  B: "cl-313-fresh-repair"
            branch = self.saved.fork(session.name, f"{session.name}-{way}")

            # We log the fork's name and how many messages it has copied.
            self.log(f"[6] {branch.name}: a copy of {len(branch.messages)} messages")

            # We send one message into this fork only: settle(way) writes "Work out one settlement: repair. Leave other ways out of it."
            self.run(branch, settle(way))

            # We start an empty list, for the settlements that this fork has filed for this way.
            found = []

            # We go through store.PROPOSALS, the list of every settlement filed.
            for proposal in store.PROPOSALS:
                # If this fork filed it, for this way, we add it to found.
                #   proposal["session"]    the fork that filed it
                #   proposal["way"]        the way it is for
                #   == (branch.name, way)  True when both are this fork's
                if (proposal["session"], proposal["way"]) == (branch.name, way):
                    found.append(proposal)

            # If the fork has filed none, we raise Unfinished, so a person goes on.
            if not found:
                raise Unfinished(f"no settlement for {way}")

            # We add the fork's last settlement to the list; found[-1] is the last item of found.
            filed.append(found[-1])

            # We log how its total is made up: the machine, and the days at the policy's dollars for a day of standstill.
            self.log(f"      ${found[-1]['machine']:,.2f} + {found[-1]['days']} days x ${claim_folder.STANDSTILL:,.2f} = ${found[-1]['total']:,.2f}")

        # We load the saved session once more with self.saved.load(), to show that no fork has added a message to it.
        baseline = self.saved.load(session.name)

        # We log how many messages it has.
        self.log(f"[6] {session.name} still has {len(baseline.messages)} messages")

        # We return the settlements, one for each way.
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
