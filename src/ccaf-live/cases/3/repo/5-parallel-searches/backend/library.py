"""
The pretend web behind the search tool: 13 sources on AI regulation in healthcare, in memory.

Every source is INVENTED for this example (publishers, numbers and rules too), so don't quote it. Two things matter here:

  seconds   how long it takes to load and read the page. Nobody waits: coordinator/clock.py only counts.
  region    the EU sources use other words ("conformity", "oversight", "high-risk"), as such texts do. A search in the
            words of the US and the UK doesn't bring them up. A search that names the EU does.
"""

from __future__ import annotations

import re

MAX_RESULTS = 3
NOTHING_FOUND = 30  # seconds for a search without a match


def _source(region: str, title: str, publisher: str, published: str, seconds: int, text: str) -> dict:
    return {"region": region, "title": title, "publisher": publisher, "published": published, "seconds": seconds, "text": text}


SOURCES = {f"R-{n:02d}": source for n, source in enumerate([
    _source("US", "Approval of AI medical devices", "Harlow Device Institute", "2025-03-11", 45,
            "US makers of AI medical devices send a plan for later updates with their application. 31 of 40 makers do so."),
    _source("US", "Medical devices after their approval", "Harlow Device Institute", "2025-06-02", 45,
            "After the approval, US makers of AI devices report each wrong result. Most reports come in the first year."),
    _source("UK", "Trying out a device before its approval", "Brackley Health Lab", "2024-11-20", 30,
            "UK makers can try out an AI device before its approval, while the regulator watches. Nine devices took part."),
    _source("US", "Patient data that trains an AI", "Eastvale Privacy Forum", "2025-01-15", 60,
            "US hospitals train AI on patient data without names and addresses. 4 in 10 patients did not know."),
    _source("UK", "Asking patients first", "Brackley Health Lab", "2025-04-08", 45,
            "UK patients can say no when their data trains an AI. 6 in 100 did."),
    _source("UK", "Where patient data stays", "Lindholm Privacy Centre", "2024-09-30", 45,
            "UK hospitals keep patient data in their own rooms, and those who train an AI come to it. Copies are not allowed."),
    _source("US", "Who pays when an AI is wrong", "Marlow Law Review", "2025-02-27", 45,
            "When an AI is wrong, a US court asks first if the doctor should have seen it. The maker pays in 3 of 11 cases."),
    _source("UK", "Who pays for a wrong AI result", "Marlow Law Review", "2025-05-19", 45,
            "A UK hospital pays for a wrong result of an AI that it chose. Its insurer asks for a list of them."),
    _source("US", "Doctors, nurses and AI tools", "Westbrook Medical School", "2025-03-30", 60,
            "US doctors and nurses take a course before they use AI tools. 7 of 10 hospitals ask for a test at the end."),
    _source("US", "Telling people that an AI tool wrote it", "Westbrook Medical School", "2024-12-12", 60,
            "US doctors tell people when AI tools wrote the letter. Two states have made that a rule."),
    _source("EU", "Conformity checks for the high-risk class", "Ostrava Policy Watch", "2025-04-14", 30,
            "In the EU, most AI for diagnosis is in the high-risk class. An outside body checks its conformity first."),
    _source("EU", "Human oversight as a duty", "Ostrava Policy Watch", "2025-06-20", 30,
            "EU clinics name a person for the oversight of each AI system. That person can switch it off."),
    _source("EU", "A second use for health records", "Lindholm Privacy Centre", "2025-05-06", 30,
            "In the EU, a public office lends out health records for research on AI. It keeps a list of every loan."),
], 1)}
NAMES = {"US": {"us", "usa", "american"}, "UK": {"uk", "british", "britain"}, "EU": {"eu", "europe", "european"}}
TOO_COMMON = {"healt", "hospi", "regul", "their", "rules", "with", "when", "that", "from"}


def words_of(text: str) -> set[str]:
    """First 5 letters of each longer word, so "device" and "devices" match."""
    return {word[:5] for word in re.findall(r"[a-z]{4,}", text.lower())} - TOO_COMMON


def search(query: str) -> tuple[list[dict], int]:
    """The best matches for a query, and how many seconds they take. No match is an answer too."""
    wanted, spoken = words_of(query), set(re.findall(r"[a-z]+", query.lower()))
    regions = {region for region, names in NAMES.items() if spoken & names}
    scores = {i: len(wanted & words_of(f"{s['title']} {s['text']}")) for i, s in SOURCES.items()}
    # A query that names a region gets sources from there. Any other query needs two words in common with a source.
    found = [i for i, s in SOURCES.items() if (s["region"] in regions if regions else scores[i] >= 2)]
    best = sorted(found, key=lambda i: (-scores[i], i))[:MAX_RESULTS]
    seconds = sum(SOURCES[i]["seconds"] for i in best) or NOTHING_FOUND
    return [{"source_id": i, **{k: v for k, v in SOURCES[i].items() if k != "seconds"}} for i in best], seconds
