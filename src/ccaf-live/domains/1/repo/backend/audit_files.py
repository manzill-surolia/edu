"""
What the audit desk works on: the documents of two claims, and what the insurer paid in two months.

The file of CL-306 has seven documents. A labour line without hours stands on three of its invoices. Two more mistakes
stand between documents: each one looks fine alone, and only two of them side by side show that something is wrong.
Nothing here changes, so there is nothing to reset: what the audit desk finds out goes to AUDITS in store.py.
"""

from __future__ import annotations

# A document has a title and lines. A line has an amount when it is on an invoice and costs something, else None.
# subjects: what more than one document of the file can speak about, as the desk wrote it on the cover.
CLAIM_FILES = {
    "CL-306": {"subjects": ("dates", "ovens", "floor", "wiring", "walls"), "documents": {
        "STATEMENT": {"title": "Statement of the customer, Grace Lim", "lines": [
            ("The water came in on 2026-12-06, at 2 in the morning.", None),
            ("The ovens, the floor, the wiring and the walls of the bakery got wet.", None)]},
        "REPORT": {"title": "Report of the assessor, two days later", "lines": [
            ("2 ovens can't be repaired. Another one stands higher and still works.", None),
            ("The floor has come up on 60 square metres.", None),
            ("The wiring of the back room has to be replaced.", None),
            ("The walls are wet up to 30 centimetres.", None)]},
        "INV-1": {"title": "Invoice of North Dry Repairs for the drying", "lines": [
            ("Work done from 2026-12-08 to 2026-12-12", None),
            ("6 dryers for 5 days, $80.00 each per day", 2400.00),
            ("Labour", 1400.00)]},
        "INV-2": {"title": "Invoice of North Dry Repairs for the back room", "lines": [
            ("Work done on 2026-12-03", None),
            ("New wiring, 50 metres at $25.00", 1250.00),
            ("Labour, 30 hours at $65.00", 1950.00)]},
        "INV-3": {"title": "Invoice of North Dry Repairs for the kitchen", "lines": [
            ("Work done on 2026-12-14", None),
            ("3 ovens at $6,500.00", 19500.00),
            ("Labour, 8 hours at $65.00", 520.00)]},
        "INV-4": {"title": "Invoice of North Dry Repairs for the tiles", "lines": [
            ("Work done from 2026-12-13 to 2026-12-14", None),
            ("New floor, 60 square metres at $70.00", 4200.00),
            ("Labour", 2600.00)]},
        "INV-5": {"title": "Invoice of North Dry Repairs for the painting", "lines": [
            ("Work done from 2026-12-14 to 2026-12-15", None),
            ("Plaster and paint for the walls, 66 square metres at $30.00", 1980.00),
            ("Labour", 2200.00)]},
    }},
    "CL-304": {"subjects": ("dates", "window"), "documents": {
        "INV-6": {"title": "Invoice of Clear Glass", "lines": [
            ("Work done on 2026-12-11", None),
            ("1 window pane at $75.00", 75.00),
            ("Labour, 1 hour at $65.00", 65.00)]},
    }},
}

# Water, storm and glass damage, paid in two months. `twice`: claims for which a second payment went out, and `again`
# the dollars of those payments. A branch office had entered them by hand, after the desk had paid.
MONTHS = {
    "water": {"october": {"claims": 60, "invoices": 84000.00, "twice": 0, "again": 0.00},
              "november": {"claims": 61, "invoices": 86010.00, "twice": 22, "again": 30800.00}},
    "storm": {"october": {"claims": 8, "invoices": 16000.00, "twice": 0, "again": 0.00},
              "november": {"claims": 9, "invoices": 19800.00, "twice": 0, "again": 0.00}},
    "glass": {"october": {"claims": 40, "invoices": 16000.00, "twice": 0, "again": 0.00},
              "november": {"claims": 38, "invoices": 15390.00, "twice": 0, "again": 0.00}},
}
LOOK_UPS = ("claims", "invoices", "paid_twice")


def claim_file(claim_id: str) -> dict:
    if claim_id not in CLAIM_FILES:
        raise LookupError(f"no claim file for {claim_id}")
    return CLAIM_FILES[claim_id]


def amounts(document: dict) -> dict[int, float | None]:
    """The amount of every line, by its number. None for a line that costs nothing."""
    return {number: amount for number, (_, amount) in enumerate(document["lines"], 1)}


def as_text(name: str, document: dict) -> str:
    """A document as Claude reads it: a title, then numbered lines."""
    lines = [f"{n}. {line}" + ("" if amount is None else f": ${amount:,.2f}") for n, (line, amount) in enumerate(document["lines"], 1)]
    return "\n".join([f"{name}: {document['title']}", *lines])


def paid_out(month: str) -> dict[str, float]:
    """What went out in a month for each kind of damage, second payments included."""
    return {kind: months[month]["invoices"] + months[month]["again"] for kind, months in MONTHS.items()}


def rise_by_kind() -> dict[str, float]:
    """How many dollars more were paid in November than in October, for each kind of damage. The largest comes first."""
    before, after = paid_out("october"), paid_out("november")
    return dict(sorted(((kind, after[kind] - before[kind]) for kind in MONTHS), key=lambda pair: -pair[1]))


def compare(kind: str, what: str) -> dict:
    """One look-up for one kind of damage: October, November, and the dollars of the rise that the difference explains.
    The three look-ups of a kind add up to its whole rise, so no dollar is explained twice."""
    if kind not in MONTHS or what not in LOOK_UPS:
        raise LookupError(f"no look-up called {kind} {what}")
    october, november = MONTHS[kind]["october"], MONTHS[kind]["november"]
    average = {"october": october["invoices"] / october["claims"], "november": november["invoices"] / november["claims"]}
    if what == "claims":
        found = {"october": october["claims"], "november": november["claims"],
                 "explains": (november["claims"] - october["claims"]) * average["october"]}
    elif what == "invoices":
        found = average | {"explains": (average["november"] - average["october"]) * november["claims"]}
    else:
        found = {"october": october["twice"], "november": november["twice"], "explains": november["again"] - october["again"]}
        if november["twice"]:
            found["who"] = "The desk made the first payment, a branch office entered the second one by hand."
    return {"kind": kind, "what": what, **found}
