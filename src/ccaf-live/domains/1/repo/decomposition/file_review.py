"""
The chain: one call for each document, then one for what lies between.

The steps are the same for every claim file, so code holds them.
  - Nobody has to plan them.
  - INSIDE and BETWEEN say what to look for.
  - The desk before sent the same two texts in one request (old_desk.py).
    Only the split is new.
"""

from __future__ import annotations

import json

from backend import audit_files, store
from claude_env import MODEL
from loop.agent_loop import quiet, words
from tools.claim_tools import schema

DESK = "at the audit desk of Brightwater Insurance, a small insurer for homes and shops"
INSIDE = """Look for lines that the shop has to explain: labour without the number of hours, an amount that doesn't fit the \
numbers in its own line, or an invoice without the day of the work."""
BETWEEN = """Look for documents that can't both be right: another number of the same things, or days in an impossible order. \
Name the invoice as the document, and the other one under against."""

ONE_DOCUMENT = f"""You check one document of a claim file {DESK}. You can't see the other documents, so don't guess what they \
say.

{INSIDE} No points is a good answer when there are none.

Then list what this document says about the subjects in the message: the numbers and the days, as the document has them."""

ACROSS = f"""You compare the documents of one claim file {DESK}. The message has the subjects that more than one document \
speaks about, and what each of them says.

{BETWEEN} No points is a good answer when there are none."""

LINE = {"type": "integer", "description": "The number in front of the line"}
WHAT = {"type": "string", "description": "What is wrong or missing, in one short sentence"}
WHOLE = 0  # instead of a line number: the point is about the whole document

# Names for the types below, from the inside out.
# One fact: what one document says about one subject.
Fact = dict

# Several facts, in a list.
Facts = list[Fact]

# Each subject -> the facts about it: {"ovens": [fact, fact, fact]}
LinkedFacts = dict[str, Facts]


def points_format(documents, against: dict | None = None) -> dict:
    """The shape of an answer about several documents.

    The short field stands last: the docs warn that a list can end too
    early when each of its entries ends with a long text.
    """
    name = {"type": "string", "enum": [*documents]}
    return schema(points={"type": "array", "items": schema(document=name, against=against or name, what=WHAT, line=LINE)})


def document_format(subjects) -> dict:
    """The shape of an answer about one document: its points, and the facts that others can be compared with."""
    return schema(points={"type": "array", "items": schema(what=WHAT, line=LINE)},
                  facts={"type": "array", "items": schema(about={"type": "string", "enum": [*subjects]},
                                                          says={"type": "string"}, line=LINE)})


def ask(client, system: str, message: str, shape: dict) -> dict | None:
    """One call with its own history, one answer in a fixed shape.

    The shape is set with structured outputs.
    None when nothing usable came back: cut off, refused, empty.
      - The caller must not take that for "no points".
    """
    response = client.messages.create(model=MODEL, max_tokens=16000, system=system, messages=[{"role": "user", "content": message}],
                                      output_config={"format": {"type": "json_schema", "schema": shape}})
    try:
        answer = json.loads(words(response)) if response.stop_reason == "end_turn" else None
    except ValueError:
        return None
    return answer if isinstance(answer, dict) and all(isinstance(answer.get(key), list) for key in shape["required"]) else None


def not_read(names, why: str) -> list[dict]:
    """No usable answer is a point of its own: a person has to look, and until then the whole document waits."""
    return [{"document": name, "against": None, "what": why, "line": WHOLE} for name in names]


def waiting(documents: dict, points: list[dict]) -> float:
    """The dollars that wait for an answer: every line with a point, once.

      - A point on a line that costs nothing, such as the day of the work,
        holds the whole invoice.
      - A statement or report that nobody has read holds all of them.
    """
    amounts = {name: audit_files.amounts(document) for name, document in documents.items()}
    held: dict[str, set[int]] = {}
    for point in points:
        name, line = point["document"], point["line"]
        if not any(amounts[name].values()):  # it costs nothing itself, but invoices are compared with it
            if line == WHOLE:
                held = {every: {WHOLE} for every in documents}
                break
            if point["against"]:  # the two were named the other way round: the invoice waits all the same
                name, line = point["against"], WHOLE
        held.setdefault(name, set()).add(line)

    total = 0.0
    for name, lines in held.items():
        whole = any(amounts[name].get(line) is None for line in lines)
        total += sum(amount or 0.0 for line, amount in amounts[name].items() if whole or line in lines)
    return total


class FileReview:
    """The check of one claim file."""

    def __init__(self, client, claim_id: str, log=quiet):
        self.client, self.claim_id, self.log = client, claim_id, log
        cover = audit_files.claim_file(claim_id)
        self.documents, self.subjects = cover["documents"], cover["subjects"]
        self.points: list[dict] = []
        self.facts: Facts = []
        self.calls = 0

    #   Good practice: review many documents one per call, with the same instructions each time, so the last document gets as much of the model's attention as the first.

    #   Bad practice: sending all seven documents in one prompt, the old way: missing labour hours were questioned on the first invoice and let through on two later ones.

    # one_document(): checks one document in a call of its own.
    #   def one_document(...)  makes a function with this name
    #   self                   the FileReview object it works on
    #   name: str              input: the document's name, "INV-3"
    #   -> None                returns nothing: it adds to self.points
    #                          and self.facts
    def one_document(self, name: str) -> None:
        # Step 2:

        # The message: the subjects, an empty line, then the document.
        #   f"..."                a text; each { } is filled with a value
        #   ', '.join(...)        the subjects as one text: "dates, ovens"
        #   \n\n                  two line breaks: an empty line between
        #   self.documents[name]  finds this document by its name
        #   as_text(...)          writes it as a title and numbered lines
        message = f"Subjects: {', '.join(self.subjects)}\n\n{audit_files.as_text(name, self.documents[name])}"

        # ask() makes one call to the model: its answer, or None.
        #   self.client           the connection to the model
        #   ONE_DOCUMENT          the instructions, the same every time
        #   message               the text made above
        #   document_format(...)  the shape that the answer must have
        answer = ask(self.client, ONE_DOCUMENT, message, document_format(self.subjects))

        # We count the call: += 1 adds one to self.calls.
        self.calls += 1

        # With no usable answer, the document waits instead of passing.
        #   points, facts = A, B   fills two names at once, in this order
        #   not_read([name], ...)  a list with one point: "not read yet"
        #   []                     an empty list: no facts
        if answer is None:
            points, facts = not_read([name], "not read yet"), []
        else:
            # A short for loop in brackets: it makes a new list of points.
            #   for p in answer["points"]  goes through the model's points
            #   {"document": name, ...}    the dict made for each one
            #   p["what"]                  reads the value under "what"
            #   "against": None            no other document is part of it
            points = [{"document": name, "against": None, "what": p["what"], "line": p["line"]} for p in answer["points"]]

            # The same for the facts: each one also gets the document's name.
            #   {"document": name, ...}  a new dict, starting with the name
            #   **fact                   copies the fact's own keys into it
            facts = [{"document": name, **fact} for fact in answer["facts"]]

        # += adds this document's points to the list for the whole file.
        self.points += points

        # += adds its facts to the list for the whole file.
        self.facts += facts

        # All points as one text, for the log: "line 3: labour without ...".
        #   for p in points             goes through the points
        #   "" if ... else f"line ..."  no number for a whole document
        #   + p["what"]                 adds what is wrong behind it
        #   "; ".join(...)              puts "; " between the points
        asked = "; ".join(("" if p["line"] == WHOLE else f"line {p['line']}: ") + p["what"] for p in points)

        # We log the document, its number of facts and its points.
        #   len(facts)            how many facts there are
        #   's' * (... != 1)      adds "s" for any number but one
        #   asked or 'no points'  'no points' when asked is empty
        self.log(f"[2] {name}: {len(facts)} fact{'s' * (len(facts) != 1)}, {asked or 'no points'}")

    #   Good practice: do the joining between chained calls in code, and pass the next call only the facts where documents overlap, so it works from a small, exact input.

    #   Bad practice: asking the model to collect and match up all the facts as well: a mechanical join becomes a guess, and the next call gets everything, not just the overlaps.

    # links(): finds the subjects that two or more documents mention.
    #   def links(self)  a function whose only input is the object
    #   -> LinkedFacts   returns a dict: each subject -> its facts
    def links(self) -> LinkedFacts:
        # Step 3:

        # {} is an empty dict. It will hold: subject -> the facts about it.
        linked = {}

        # We go through each subject of the claim file.
        for subject in self.subjects:
            # A short for loop with a test: only the facts about this subject.
            #   [fact for ...]               what goes into the new list
            #   for fact in self.facts       goes through all the facts
            #   if fact["about"] == subject  keeps it only when this is true
            facts = [fact for fact in self.facts if fact["about"] == subject]

            # The documents that these facts come from, each named once.
            #   fact["document"] for ...  the document's name of every fact
            #   dict.fromkeys(...)        as dict keys, no name repeats
            #   list(...)                 turns the keys back into a list
            names = list(dict.fromkeys(fact["document"] for fact in facts))

            # len(names) counts the documents. Only two or more go on the map; each document alone was checked in Step 2.
            if len(names) > 1:
                # We store the facts in linked, under the subject's name.
                linked[subject] = facts

                # We log the subject and the documents that speak about it.
                self.log(f"[3] {subject}: {', '.join(names)}")

        # We return the map of linked facts.
        return linked

    #   Good practice: give the cross-check call only the linked facts, not the points found so far, so it looks for itself instead of anchoring on earlier findings.

    #   Bad practice: showing the integration pass the earlier points: it tends to look where the others already looked, and misses mismatches between documents.

    # across(): one call that compares the documents with each other.
    #   def across(...)      makes a function with this name
    #   self                 the FileReview object it works on
    #   linked: LinkedFacts  input: each subject -> the facts about it
    #   -> None              returns nothing: it adds to self.points
    def across(self, linked: LinkedFacts) -> None:
        # Step 4:

        # One call for all linked facts. The points so far are not sent.
        #   A if linked else None  A when linked has facts, None when empty
        #   ACROSS                 the instructions for comparing
        #   json.dumps(linked)     writes the dict as JSON text
        #   points_format(...)     the shape that the answer must have
        answer = ask(self.client, ACROSS, json.dumps(linked), points_format(self.documents)) if linked else None

        # bool(linked) is True or False, and += counts those as 1 or 0: a call is counted only when it was made.
        self.calls += bool(linked)

        # We log how many facts the call got, and how many points it didn't.
        #   linked.values()  the lists of facts, without the subjects
        #   map(len, ...)    the length of each list
        #   sum(...)         adds the lengths up
        self.log(f"[4] one call with {sum(map(len, linked.values()))} facts, and none of the {len(self.points)} points so far")

        # The points of the answer: each names two documents that don't fit.
        #   A if answer else []  A when there is an answer, else no points
        found = answer["points"] if answer else []

        # We log each point found: the document, the one it doesn't fit, and what is wrong.
        for p in found:
            self.log(f"[4]   {p['document']} against {p['against']}: {p['what']}")

        # The documents that this call has seen, each named once.
        #   {... for ... for ...}         makes a set: nothing in it repeats
        #   for facts in linked.values()  goes through the lists of facts
        #   for fact in facts             then through each list's facts
        #   if answer else set()          an empty set without an answer
        compared = {fact["document"] for facts in linked.values() for fact in facts} if answer else set()

        # Not compared is not the same as "it fits", so these wait.
        #   left := [...]         makes a list and names it, inside the if
        #   name not in compared  true when the call didn't see it
        #   if (a list)           true when the list has anything in it
        if left := [name for name in self.documents if name not in compared]:
            self.log(f"[4]   not compared yet, so they wait: {', '.join(left)}")

        # We add two lists to the file's points.
        #   found + not_read(...)  joins the two lists into one
        #   not_read(left, ...)    one point for each document that is left
        self.points += found + not_read(left, "not compared with the others yet")

    # run(): the whole review of a claim file, in an order that code fixes.
    #   def run(...)  makes a function with this name
    #   self          the FileReview object it works on
    #   across: bool  input: True for a chain, False for a single pass
    #   -> dict       returns what was filed for the claim file
    def run(self, across: bool) -> dict:
        # First each document alone, one call for each (Step 2).
        for name in self.documents:
            self.one_document(name)

        # Then, in a chain, one call between the documents (Steps 3, 4).
        #   self.links()      facts on subjects in two or more documents
        #   self.across(...)  gets them as its input and compares them
        if across:
            self.across(self.links())

        # What was found is filed, and nothing is paid.
        #   store.file_audit(...)  stores the dict under the claim's number
        #   waiting(...)           the dollars that wait for an answer
        return store.file_audit(self.claim_id, {"points": self.points, "calls": self.calls,
                                                "waits": waiting(self.documents, self.points)})
