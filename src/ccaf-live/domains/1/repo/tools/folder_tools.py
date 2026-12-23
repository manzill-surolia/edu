"""
D1.7 · The three tools of a long investigation: read a document, keep the findings, work out a settlement

Every session gets the same three, also a resumed one and a fork: what a saved conversation says about its tools has to
stay true. Which version a session has read, and what a finding rests on, is noted in sessions/long_claim.py.
"""

from __future__ import annotations

from backend import claim_folder, store
from tools.claim_tools import fail, ok, schema

SUBJECTS = {"damage": "what has to be replaced in the machine", "repair": "price and days of the repair",
            "new press": "price and days of a new press", "age": "full years of use",
            "value": "what the policy pays for a replaced press", "standstill": "what the policy pays for a day"}
WAYS = ("repair", "replace")
DOCUMENT = {"type": "string", "enum": [*claim_folder.NAMES]}

TOOLS = [
    {"name": "read_document",
     "description": "Read one document of the claim's folder as it is now. Use it for a document that isn't in this "
                    "conversation yet, or when a message says that it was replaced. Ask for several in one reply. Don't read a "
                    "document again without such a message: its text is still here.",
     "input_schema": schema(document=DOCUMENT)},
    {"name": "save_findings",
     "description": "Keep what you have found out, one finding per subject. A new finding replaces the one on the same "
                    "subject. Use it once you have read what a message asks about, and before you answer. The subjects: "
                    + "; ".join(f"{name} ({what})" for name, what in SUBJECTS.items()) + ".",
     "input_schema": schema(findings={"type": "array", "items": schema(
         about={"type": "string", "enum": [*SUBJECTS]},
         says={"type": "string", "description": "The finding in a few words, with the dollars and the days"},
         documents={"type": "array", "items": DOCUMENT, "description": "Every document it was worked out from, not only the last one"})})},
    {"name": "propose_settlement",
     "description": "File one settlement for the claims manager to choose from. It pays nothing. Use it only when a message asks "
                    "for a settlement, and only for the way it asks about. The tool adds the money for the standstill.",
     "input_schema": schema(way={"type": "string", "enum": [*WAYS]},
                            machine={"type": "number", "description": "Dollars for the machine alone: the repair, or the value of a replaced press"},
                            days={"type": "integer", "description": "Days until the machine runs again, this way"})},
]


def finding(entry: dict) -> tuple[str, dict]:
    """One finding from Claude's input, checked. Returns its subject and the rest."""
    about, says, documents = entry["about"], entry["says"], entry["documents"]
    if about not in SUBJECTS:
        raise ValueError(f"no subject called {about}; there are {', '.join(SUBJECTS)}")
    if not isinstance(says, str) or not says.strip():
        raise ValueError(f"the finding about {about} says nothing")
    if not isinstance(documents, list) or not documents or not set(documents) <= set(claim_folder.NAMES):
        raise ValueError(f"the finding about {about} needs the documents it rests on, from {', '.join(claim_folder.NAMES)}")
    return about, {"says": says.strip(), "documents": documents}


def call_tool(name: str, args: dict, session: str) -> dict:
    """Read a document or file a settlement. `session` is the name of the conversation that asks."""
    try:
        if name == "read_document":
            return ok(claim_folder.document(args["document"]))
        if name == "propose_settlement":
            return ok(store.propose(claim_folder.CLAIM_ID, args["way"], float(args["machine"]), int(args["days"]),
                                    claim_folder.STANDSTILL, session))
        return fail(f"no tool called {name}")
    except KeyError as missing:
        return fail(f"the input has no {missing}")
    except (LookupError, OverflowError, TypeError, ValueError) as problem:
        return fail(str(problem))
