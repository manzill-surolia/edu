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
        self.facts: list[dict] = []
        self.calls = 0

    def one_document(self, name: str) -> None:
        # Step 2: Run per-file local analysis passes: review each document in a call of its own, with the same instructions.
        #
        #   CL-306's file holds seven documents. Sent all at once, the old way, attention spreads thin: labour without the number of hours was asked about on INV-1 and passed on INV-4 and INV-5. One call per document, with the same instructions each time, gives the last invoice as much attention as the first, to avoid attention dilution.
        #
        #   Good practice: review many documents one per call, with the same instructions each time, so the last document gets as much of Claude's attention as the first.
        #   Bad practice: sending all seven documents in one prompt, the old way: missing labour hours were questioned on the first invoice and let through on two later ones.
        #
        #   So each document gets a call with only the subjects and its own text, and its points and facts are kept for the next steps: one_document(name) makes that call.
        # The request holds the subjects to look for and this one document, from audit_files.as_text(name, document); nothing else.
        message = f"Subjects: {', '.join(self.subjects)}\n\n{audit_files.as_text(name, self.documents[name])}"
        # ask(client, ONE_DOCUMENT, message, document_format(subjects)) uses the same instructions for every document.
        answer = ask(self.client, ONE_DOCUMENT, message, document_format(self.subjects))
        self.calls += 1
        # A document whose answer didn't come back gets a point from not_read(names, why), so it waits instead of passing.
        if answer is None:
            points, facts = not_read([name], "not read yet"), []
        # Its points and facts are tagged with the document's name, so the next steps know where each one came from.
        else:
            points = [{"document": name, "against": None, "what": p["what"], "line": p["line"]} for p in answer["points"]]
            facts = [{"document": name, **fact} for fact in answer["facts"]]
        # Every document's points and facts go into one list for the whole file.
        self.points += points
        self.facts += facts
        asked = "; ".join(("" if p["line"] == WHOLE else f"line {p['line']}: ") + p["what"] for p in points)
        self.log(f"[2] {name}: {len(facts)} fact{'s' * (len(facts) != 1)}, {asked or 'no points'}")

    def links(self) -> dict[str, list[dict]]:
        # Step 3: Join the prompt chaining steps in code: map the subjects that two or more documents speak about.
        #
        #   To check whether the documents fit together, the next call needs to know where they meet: the ovens are in the statement, the report and INV-3, the dates in six documents. Laid side by side, the facts show which subjects more than one document speaks about, and only those can disagree between documents.
        #
        #   Good practice: do the joining between chained calls in code, and pass the next call only the facts where documents overlap, so it works from a small, exact input.
        #   Bad practice: asking Claude to collect and match up all the facts as well: a mechanical join becomes a guess, and the next call gets everything, not just the overlaps.
        #
        #   So code, not Claude, lays the facts of all documents side by side and keeps each subject that two or more documents speak about: links() returns that map for across(linked).
        linked = {}
        # For each subject: the facts of all documents about it, and the documents they come from, each named once.
        for subject in self.subjects:
            facts = [fact for fact in self.facts if fact["about"] == subject]
            names = list(dict.fromkeys(fact["document"] for fact in facts))
            # Only a subject that two or more documents speak about goes on the map; each document alone was checked in Step 2.
            if len(names) > 1:
                linked[subject] = facts
                self.log(f"[3] {subject}: {', '.join(names)}")
        return linked

    def across(self, linked: dict[str, list[dict]]) -> None:
        # Step 4: Run a cross-file integration pass: one more call that looks only at what stands between the documents.
        #
        #   Prompt chaining patterns break reviews into sequential steps: first each document alone, then the documents together. This second call must look for itself: shown the points found so far, it would look where the others had looked. Given only the linked facts, it finds that INV-2's work was done before the water came in, and that INV-3 bills 3 ovens where the report has 2.
        #
        #   Good practice: give the cross-check call only the linked facts, not the points found so far, so it looks for itself instead of anchoring on earlier findings.
        #   Bad practice: showing the integration pass the earlier points: it tends to look where the others already looked, and misses mismatches between documents.
        #
        #   So the last call gets the map of linked facts and none of the points so far, and asks what doesn't fit between the documents: across(linked) makes it.
        # ask(client, ACROSS, json.dumps(linked), points_format(documents)) sends only the linked facts; with no links, no call is made.
        answer = ask(self.client, ACROSS, json.dumps(linked), points_format(self.documents)) if linked else None
        # The call is counted only when it was made.
        self.calls += bool(linked)
        self.log(f"[4] one call with {sum(map(len, linked.values()))} facts, and none of the {len(self.points)} points so far")
        # found holds its points, each naming the two documents that don't fit, such as INV-3 against REPORT.
        found = answer["points"] if answer else []
        for p in found:
            self.log(f"[4]   {p['document']} against {p['against']}: {p['what']}")

        # What this call has not seen is not compared, and that is not the same as "it fits".
        compared = {fact["document"] for facts in linked.values() for fact in facts} if answer else set()
        if left := [name for name in self.documents if name not in compared]:
            self.log(f"[4]   not compared yet, so they wait: {', '.join(left)}")
        self.points += found + not_read(left, "not compared with the others yet")

    def run(self, across: bool) -> dict:
        """The whole chain, or one pass over each document alone. What was found is filed, and nothing is paid."""
        for name in self.documents:
            self.one_document(name)
        if across:
            self.across(self.links())
        return store.file_audit(self.claim_id, {"points": self.points, "calls": self.calls,
                                                "waits": waiting(self.documents, self.points)})
