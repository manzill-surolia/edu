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

        # If ask() gave None, there is no usable answer: the document waits instead of passing.
        if answer is None:
            # not_read() makes a list with one point, "not read yet", for this document.
            points = not_read([name], "not read yet")

            # facts is an empty list: an unread document gives no facts.
            facts = []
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

        # point_texts is an empty list: it will hold each point as a short text, "line 3: labour without hours".
        point_texts = []

        # We go through this document's points with a for loop.
        for p in points:
            # A point about the whole document (WHOLE) gets no line number in front; any other gets "line 3: ".
            if p["line"] == WHOLE:
                where = ""
            else:
                where = f"line {p['line']}: "

            # We put what is wrong behind the line number, and append() adds the text to point_texts.
            point_texts.append(where + p["what"])

        # "; ".join() makes all points one text for the log, with "; " between them.
        asked = "; ".join(point_texts)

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
            # facts is an empty list: it will hold only the facts about this subject.
            facts = []

            # We go through all the facts of the claim file, from every document.
            for fact in self.facts:
                # If the fact is about this subject, append() adds it to facts; the others are left out.
                if fact["about"] == subject:
                    facts.append(fact)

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

        # If linked has facts, we make the call; with nothing linked there is nothing to compare, so we make no call.
        if linked:
            # ask() makes one call for all linked facts; the points so far are not sent.
            #   ACROSS              the instructions for comparing
            #   json.dumps(linked)  writes the dict as JSON text
            #   points_format(...)  the shape that the answer must have
            answer = ask(self.client, ACROSS, json.dumps(linked), points_format(self.documents))
        else:
            # No call was made, so there is no answer: answer is None.
            answer = None

        # bool(linked) is True or False, and += counts those as 1 or 0: a call is counted only when it was made.
        self.calls += bool(linked)

        # linked.values() gives the lists of facts, without the subjects.
        fact_lists = linked.values()

        # We count the facts that the call got: the lengths of the lists, added up.
        #   map(len, fact_lists)  the length of each list
        #   sum(...)              adds the lengths up
        fact_count = sum(map(len, fact_lists))

        # We log how many facts the call got, and how many points it didn't.
        self.log(f"[4] one call with {fact_count} facts, and none of the {len(self.points)} points so far")

        # If there is an answer, found is its points, each naming two documents that don't fit; without one, found is an empty list.
        if answer:
            found = answer["points"]
        else:
            found = []

        # We log each point found: the document, the one it doesn't fit, and what is wrong.
        for p in found:
            self.log(f"[4]   {p['document']} against {p['against']}: {p['what']}")

        # compared is an empty set: it will hold the documents that this call has seen, each named once.
        compared = set()

        # Only with an answer do we fill compared: a call that gave no usable answer compared nothing, so every document must wait.
        if answer:
            # We go through the lists of facts in linked.values(), one list per subject.
            for facts in linked.values():
                # For each fact in the list, add() puts its document's name in the set; a name already there is not added twice.
                for fact in facts:
                    compared.add(fact["document"])

        # left is an empty list: it will hold the documents that the call didn't see.
        left = []

        # We go through the names of the claim file's documents, in their order.
        for name in self.documents:
            # If the call didn't see this document (not in compared), append() adds it to left.
            if name not in compared:
                left.append(name)

        # Not compared is not the same as "it fits", so these wait: if left has any names in it, we log them.
        if left:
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
