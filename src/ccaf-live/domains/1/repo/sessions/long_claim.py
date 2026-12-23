"""
D1.7 · The long claim: resume it, start fresh, or fork it
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - `claude --resume <name>` goes on with a saved session and all it has
    read. That is right while what it has read is still true.
  - Don't count on a resumed session to notice that a file has changed.
    When a few have, name them, and Claude reads only those again.
  - When most of it is out of date, start a new session with a
    structured summary and the current files. Leave old tool results out.
  - fork_session (CLI: --fork-session) copies a session. Two approaches
    then start from the same analysis and don't see each other.

KEY IDEAS
  - Look at what has changed first, then choose. The time that has
    passed and the length of the conversation don't decide it.
  - Distractor: "resume, and tell Claude to read a file again if it has
    changed". Wrong: the old text is still in the conversation, and
    nothing there shows that it is old.
  - Distractor: "fork the old session, then the old one is safe". Wrong
    here: a fork copies the out-of-date texts too.
  - Distractor: "a fresh start with a summary is always the clean way".
    Wrong when nothing has changed: a summary drops details that are
    still true.
  - Distractor: "a subagent for each approach". Wrong: a subagent
    starts with an empty history, so the analysis would be missing.

RUN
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
        """One message of ours, up to Claude's answer. SYSTEM and the tools are the same for every session: the saved
        messages belong to them. A run that breaks off is not saved, so the session stays as it was before."""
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

    def up_to_date(self, name: str, compare: bool = False) -> Session:
        """The session to go on with, after code has looked at what was replaced since it was saved."""
        session = self.saved.load(name)
        way = way_on(session, compare)
        rest = f", {len(way.shaky)} of {len(session.findings)} findings rest on {'it' if len(way.replaced) == 1 else 'them'}" if way.replaced else ""
        self.log(f"[2] {len(way.replaced)} of {len(session.versions)} documents replaced{rest}: {way.way}")
        self.log(f"    Claude Code: {in_claude_code(way, name)}")
        before = session.findings

        if way.way == FRESH:
            session, message = fresh_from(session, self.saved.free_name(f"{name}-fresh"), way.replaced)
            self.log(f"[4] {session.name}: no old message, but a summary. {len(session.findings)} findings hold, "
                     f"{len(SUBJECTS) - len(session.findings)} are open, {len(way.replaced)} new texts")
            self.run(session, message)
            self.log(f"[4] read by itself: {', '.join(self.read) or 'nothing'}")
        elif way.way == NAME_CHANGES:
            # Step 5: Only a part was replaced, so the conversation is still worth having. But Claude can't see that
            # something has changed: the message names it, so only that has to be read again.
            self.run(session, replaced_note(way.replaced))
            self.log(f"[5] named: {', '.join(way.replaced)}; read again: {', '.join(self.read) or 'nothing'}")

        for about in SUBJECTS:
            was, now = (found.get(about, {}).get("says", "open") for found in (before, session.findings))
            if was != now:
                self.log(f"      {about}: {was} -> {now}")
        if left := replaced_since(session):  # Claude has not read it again: its word that it has would not count
            raise Unfinished(f"{', '.join(left)} not read again")
        return session

    def ask(self, name: str, question: str) -> str:
        """A question about the claim. Most of the time nothing has changed, and the answer is in the conversation."""
        session = self.up_to_date(name)
        # Step 3: Resume. The saved messages go in front, the question behind them, and nothing is read or
        # worked out a second time. Every detail is still there, also one that nobody put into a finding.
        loaded = len(session.messages)
        run = self.run(session, question)
        self.log(f"[3] {loaded} messages loaded, 1 question added, read again: {', '.join(self.read) or 'nothing'}")
        if not run.answer.strip():
            raise Unfinished("no answer")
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
