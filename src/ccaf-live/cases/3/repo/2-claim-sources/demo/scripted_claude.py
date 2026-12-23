"""For coordinator/pipeline.py and the tests: the topic, and the replies of a scripted Claude.

BEFORE: three subagents read their sources and write summaries, then synthesis writes a report from the summaries.
AFTER:  the same three hand over findings. Mistakes are scripted, so the checks have something to find:
        web-search rewords an excerpt and leaves a url empty; synthesis adds a claim of its own and forgets F3."""

from __future__ import annotations

import json

from backend import library
from claude_env import reply, text, tool_use

TOPIC = "blockchain in clinical trials"
DOMAINS = ["enrollment", "trial data"]
DOCUMENTS = ["enrollment-review.pdf", "sponsor-survey.pdf"]


def calls(tool: str, argument: str, *values: str):
    return reply("tool_use", *[tool_use(f"{tool}-{n}", tool, {argument: value}) for n, value in enumerate(values, 1)])


SEARCH = calls("search_web", "query", "blockchain trial enrollment")
READ = calls("read_document", "name", *DOCUMENTS)
STUDIES = calls("search_studies", "query", "blockchain trial audit")


def as_json(**value: list):
    return reply("end_turn", text(json.dumps(value)))


def finding(source: dict, claim: str, excerpt: str, source_type: str, confidence: str, domain: str) -> dict:
    return {"claim": claim, "evidence_excerpt": excerpt,
            "source_url": source["url"], "source_document_name": source["title"], "source_type": source_type,
            "publication_date": source["published"], "confidence_level": confidence, "domain": domain}


# The five findings. F1 to F5 is the order in which synthesis gets them.
F1 = finding(library.WEB[0], "In a pilot with no comparison group, blockchain consent cut enrollment delays from 4 weeks to 1",
             "Enrollment delays fell from 4 weeks to 1 week. The pilot had no comparison group.",
             "peer_reviewed", "medium", "enrollment")
F2 = finding(library.WEB[1], "Customers of one start-up enroll patients 30% faster",
             "Our customers enroll patients 30% faster.", "other", "low", "enrollment")
F3 = finding(library.DOCUMENTS[0],
             "Based on a comparison with similar trials, enrollment takes the same time with a blockchain",
             "p. 14: Enrollment took the same time in both groups.", "peer_reviewed", "high", "enrollment")
F4 = finding(library.DOCUMENTS[1], "Time stamps showed 9 of 12 sponsors late changes to their trial data",
             "p. 7: Time stamps showed 9 of 12 sponsors late changes.", "industry_report", "medium", "trial data")
F5 = finding(library.STUDIES[0], "Inspectors accept a ledger as an audit trail if every entry names its author",
             "Inspectors accept it if every entry names its author.", "regulatory", "high", "trial data")

INVENTED = "Trials finish sooner and cost less"  # synthesis's own idea, in both runs: no source says so
BEFORE = [
    SEARCH, reply("end_turn", text("Studies and vendors agree that blockchain speeds up enrollment a lot.")),
    READ, reply("end_turn", text("Blockchain helps sponsors spot late changes to trial data. Results on enrollment are mixed.")),
    STUDIES, reply("end_turn", text("Inspectors accept a blockchain ledger as an audit trail.")),
    reply("end_turn", text(f"Blockchain reduces trial enrollment time. {INVENTED}. Late changes to trial data come to light. "
                           "Inspectors accept a ledger as an audit trail.")),
]


def claim(words: str, behind: list[str], against: list[str], confidence: str) -> dict:
    return {"claim": words, "supporting_findings": behind, "contradicting_findings": against,
            "confidence_assessment": confidence}


ENROLLMENT = "Blockchain reduces trial enrollment time"
OTHERS = [claim("Time stamps bring late changes to trial data to light", ["F4"], [], "medium"),
          claim("Inspectors accept a ledger if every entry names its author", ["F5"], [], "high")]
GAPS = ["What does a blockchain cost a sponsor?"]
FIRST_DRAFT = [claim(ENROLLMENT, ["F1", "F2"], [], "high"), claim(INVENTED, [], [], "medium"), *OTHERS]
LAST_DRAFT = [claim(ENROLLMENT, ["F1", "F2"], ["F3"], "low"), *OTHERS]
AFTER = [
    SEARCH,
    as_json(findings=[F1 | {"evidence_excerpt": "Enrollment delays dropped from 4 weeks to just 1 week."},
                      F2 | {"source_url": ""}]),
    as_json(findings=[F1, F2]),
    READ, as_json(findings=[F3, F4]),
    STUDIES, as_json(findings=[F5]),
    as_json(claims=FIRST_DRAFT, coverage_gaps=GAPS),
    as_json(claims=LAST_DRAFT, coverage_gaps=GAPS),
]
