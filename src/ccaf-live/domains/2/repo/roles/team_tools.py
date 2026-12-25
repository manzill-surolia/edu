"""
Four team tools: the event's facts, and three narrow ones for the writer.

Work is one event report while the team works on it.
  - Only code writes into it, from what the tools really returned.
  - So verify_fact and roles/gate.py never believe an agent's sentence.
ask_coordinator is described here, but roles/event_desk.py runs it:
  - it has to start another agent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend import public_web, store
from descriptions.contracts import schema

# Names for the types below, from the inside out.
# One checked figure: its source and its words, ("TC-127", "$90").
CheckedFigure = tuple[str, str]

# All checked figures of one report; a set holds each of them once.
CheckedFigures = set[CheckedFigure]

RECORD_EVENT = {
    "name": "record_event",
    "description": """PURPOSE: Takes down the facts of an event from its claim form. All other look-ups depend on them.
INPUT: flight, such as TA214. date, such as 2026-11-12. place, the city, such as Porto. cause: strike, weather or other.
RETURNS: flight, date, place, cause, pages (the web addresses that belong to this event).
USE WHEN: a claim form has come in, before anything is looked up.
NOT FOR: reading what a page says: use retrieve_external_url.
EXAMPLE: "TA214 on 2026-11-12: strike in Porto." -> {"flight": "TA214", "date": "2026-11-12", "place": "Porto", "cause": "strike"}""",
    "strict": True,  # the API holds the input to this schema; whether the values are right is for the code to check
    "input_schema": schema(flight={"type": "string", "pattern": r"^[A-Z]{2}\d+$", "description": "The flight number, such as TA214"},
                           date={"type": "string", "pattern": r"^\d{4}-\d\d-\d\d$", "description": "The day, such as 2026-11-12"},
                           place={"type": "string", "description": "The city as the form writes it, such as Porto"},
                           cause={"type": "string", "enum": ["strike", "weather", "other"], "description": "What the form gives as the reason"})}

WRITER_TOOLS = [
    {"name": "verify_fact",
     "description": """PURPOSE: Checks one figure or date in a source of the findings. It opens nothing new.
INPUT: source, as the findings name it, such as TC-127. words, the figure with its unit, as the report will say it, such as $90.
RETURNS: source, words, is_verified (true or false), note (what the source says about it).
USE WHEN: a figure or a date is about to go into a report.
NOT FOR: something that no finding answers: use ask_coordinator.
EXAMPLE: "Do we really pay $90 for TC-127?" -> {"source": "TC-127", "words": "$90"}""",
     "input_schema": schema(source={"type": "string", "description": "A source exactly as the findings name it, such as TC-127"},
                            words={"type": "string", "description": "The figure with its unit, such as $90 or 3 hours"})},
    {"name": "ask_coordinator",
     "description": """PURPOSE: Hands an open question to the coordinator, who lets a colleague look it up.
INPUT: question, one sentence that a colleague can understand without the report.
RETURNS: question, answer, sources (where the answer comes from; verify_fact can check them from now on).
USE WHEN: the report needs something that no finding answers.
NOT FOR: a figure that a finding already has: use verify_fact.
EXAMPLE: "Did it rain?" -> {"question": "What was the weather like in Porto on 2026-11-12?"}""",
     "input_schema": schema(question={"type": "string", "description": "One complete question"})},
    {"name": "file_report",
     "description": """PURPOSE: Puts the finished report into the claims team's folder.
INPUT: text, one fact per line. Each line ends with its source in square brackets, such as [TC-127].
RETURNS: report_id, lines (how many).
USE WHEN: the report is complete and its figures are checked.
NOT FOR: a figure that nobody has checked: use verify_fact.
EXAMPLE: "The ground staff was on strike." -> {"text": "The ground staff of the airport was on strike. [DOC-35]"}""",
     "input_schema": schema(text={"type": "string", "description": "The whole report"})},
]


@dataclass
class Work:
    document_id: str  # the claim form that starts the report
    event: dict = field(default_factory=dict)  # what record_event has taken down
    sources: dict[str, str] = field(default_factory=dict)  # source -> its text: everything the team has opened
    verified: CheckedFigures = field(default_factory=set)  # (source, words) that verify_fact has found
    report_id: str = ""  # the report that was filed

    def keep(self, opened: dict[str, str]) -> None:
        for source, text in opened.items():
            known = self.sources.get(source, "")
            if text not in known:  # a search shows one sentence of a document; its full text takes the place of that
                self.sources[source] = text if known in text else f"{known} {text}"


def sources_in(name: str, data: dict) -> dict[str, str]:
    """What a look-up has opened: the name under which a finding cites it -> the text."""
    if name == "retrieve_external_url":
        return {data["url"]: data["text"]}
    if name == "retrieve_internal_document":
        return {data["document_id"]: data["text"]}
    if name == "query_document_index":
        return {match["document_id"]: match["sentence"] for match in data["matches"]}
    if name == "extract_coverage_terms":
        return {data["policy_id"]: data["source_quote"]}
    if name == "verify_claim_against_policy":
        covered = "covered" if data["is_covered"] else "not covered"
        return {data["claim_id"]: f"{data['claim_id']} is {covered}, ${data['payable']:.2f} can be paid. {data['reason']}."}
    return {}


def plain(text: str) -> str:
    """$1,180.00 and $1180 are the same figure: no commas inside a number, no .00, and single spaces."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    text = re.sub(r"(?<=\d)\.0+(?!\d)", "", text)
    return re.sub(r"[ \t]+", " ", text)


def whole(words: str) -> re.Pattern:
    """Finds the words only as a whole: $90 is not in $900, and 7 hours is not in 17 hours."""
    return re.compile(rf"(?<![\w$.-]){re.escape(plain(words).strip())}(?![\w-]|[.,:]\d)", re.I)


def in_full(text: str, found: re.Match) -> bool:
    """False for "10 minutes" when the text says "7 hours 10 minutes": half of a figure is a wrong figure."""
    return not re.search(r"\d (?:days?|hours?) $", text[:found.start()]) and not re.match(r" \d+ (?:hours?|minutes?)", text[found.end():])


def record_event(work: Work, flight: str, date: str, place: str, cause: str) -> dict:
    facts = {"flight": flight, "date": date, "place": place, "cause": cause}
    said = [flight, date, place] + ([cause] if cause != "other" else [])
    if missing := [value for value in said if not whole(value).search(work.sources[work.document_id])]:
        raise LookupError(f"{work.document_id} doesn't mention {', '.join(missing)}. Take the facts from it as they are")
    if work.event and any(work.event[name] != value for name, value in facts.items()):
        raise ValueError(f"this report is about {work.event['flight']} on {work.event['date']}, and that can't change any more")
    work.event = facts | {"pages": public_web.addresses(flight, place, date)}
    return work.event


#   Good practice: For a routine check, give an agent a narrow tool that does just that, such as checking one figure in a known source, not an open look-up it could wander with.

#   Bad practice: Letting the writer check one figure with a general web or document look-up: it can open any page and start the research again, outside its job.

# verify_fact(): the writer's narrow tool: it checks that one figure stands in one source of the findings.
#   def verify_fact(...)  makes a function with this name
#   work: Work            input: the report in work, with the sources that
#                         the team has opened
#   source: str           input: the name of a source, "TC-127"
#   words: str            input: the figure with its unit, "$90"
#   -> dict               returns the answer: is_verified, True or False,
#                         and what the source says
def verify_fact(work: Work, source: str, words: str) -> dict:
    # Step 5:

    # If the source is not one of the findings' sources (work.sources), we raise a LookupError that names them and sends anything new to ask_coordinator.
    #   source not in work.sources  True when the team hasn't opened it
    #   raise LookupError(f"...")   stops here with an error; its text
    #                               goes back to the writer
    #   ', '.join(work.sources)     the names of the opened sources, as one
    #                               text: "DOC-34, ..., TC-118, TC-127"
    if source not in work.sources:
        raise LookupError(f"{source} is not a source of these findings. They are: {', '.join(work.sources)}. For anything new use ask_coordinator")

    # A bare number such as 90 could stand for anything, so we raise a ValueError: the figure needs its unit.
    #   re.fullmatch(..., words)  a match only when all of words fits
    #                             the pattern
    #   r"[\d\s.,]+"              the pattern: only digits, spaces, dots
    #                             and commas, one or more of them
    #   raise ValueError(f"...")  stops here with an error; its text
    #                             goes back to the writer
    if re.fullmatch(r"[\d\s.,]+", words):
        raise ValueError(f"{words} alone can stand for anything. Give the figure with its unit, as the report will say it")

    # plain() writes the source's figures one way, so $1,180.00 and $1180 are the same.
    text = plain(work.sources[source])

    # whole() makes a search pattern that finds the figure only as a whole: $90, but not inside $900.
    pattern = whole(words)

    # We start with found set to False: it becomes True only when we find the figure in the text, in full.
    found = False

    # We go through every place in the text where the pattern fits (pattern.finditer() gives one match for each).
    for match in pattern.finditer(text):
        # If in_full() says this place holds the whole figure, we count it; it is False for half of one: "10 minutes" where the text says "7 hours 10 minutes".
        if in_full(text, match):
            # We set found to True: the figure stands in the text in full.
            found = True

            # One place is enough, so we leave the for loop with break and look at no more places.
            break

    # Only a figure that was found goes into work.verified, which must_wait() reads before file_report.
    if found:
        # We write the figure one way, as the sources are, with plain(), and cut the spaces at its ends with .strip(): "$90".
        figure = plain(words).strip()

        # We put the pair (source, figure), ("TC-127", "$90"), into the set work.verified with .add(); a set holds the same pair only once.
        work.verified.add((source, figure))

    # We return the source, the words, is_verified, and what the source says, as a note.
    return {"source": source, "words": words, "is_verified": found, "note": f"The source says: {text}"}


def file_report(work: Work, text: str) -> dict:
    filed = store.file_report(text)
    work.report_id = filed["report_id"]
    return {"report_id": filed["report_id"], "lines": len([line for line in text.splitlines() if line.strip()])}


HANDLERS = {"record_event": record_event, "verify_fact": verify_fact, "file_report": file_report}
