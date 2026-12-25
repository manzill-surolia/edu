"""
The compact hand-over: all the coordinator sees of a subagent's work.

Code builds it from what it recorded while the subagent worked.
  - Claude picks the findings that matter most and adds one line of advice.
  - Claude counts nothing, so it can't miscount.
  - The hand-over never grows past BUDGET.
"""

from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass, field

BUDGET = 500  # tokens for one hand-over, as in the case study
MAX_KEY_FINDINGS = 5  # maxItems in .claude/schemas/subagent_output_compact.json
CHARS_PER_TOKEN = 2.7  # the docs' glossary: 3.5 for older models, and newer ones make 30 percent more tokens
KINDS = {"peer_reviewed": "peer_reviewed_count", "industry_report": "industry_reports_count", "news": "news_count"}


def tokens(value: object) -> int:
    """How many tokens a request or a hand-over takes. A rough estimate: the API reports the true number in `usage`."""
    def fields(block: object) -> object:  # a block of a reply is an object, scripted or from the SDK
        return getattr(block, "__dict__", str(block))

    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=fields)
    return round(len(text) / CHARS_PER_TOKEN)


@dataclass
class Work:
    """What one subagent really did. Its tools fill this in, not its words."""
    domains: list[str]  # what it was asked for
    pages: dict[str, list[str]] = field(default_factory=dict)  # domain -> the urls its search returned
    findings: list[dict] = field(default_factory=list)  # everything it saved
    stopped: str = ""  # why it ended early; empty when it ended normally

    def saved(self, domain: str) -> int:
        return sum(finding["domain"] == domain for finding in self.findings)

    def finished(self, domain: str) -> bool:
        """Searched, and nothing it read got lost. Then the same kind of subagent has no reason to look again."""
        if domain not in self.pages:
            return False
        used = {finding["source_url"] for finding in self.findings}
        unused = [url for url in self.pages[domain] if url not in used]
        return not unused or (not self.stopped and self.saved(domain) > 0)


# compact(): builds the hand-over in the format of .claude/schemas/subagent_output_compact.json, all the coordinator sees of one subagent.
#   def compact(...)       makes a function with this name; research() in
#                          subagents/research.py runs it at the end
#   work: Work             input: what the subagent really did: its
#                          domains, the pages it found, its findings
#   location: str          input: the file with everything, ending in
#                          "web-search-1_findings_full.json"
#   chosen: object = ()    input: the ids the model picked, [3, 1, 7];
#                          () when it is left out
#   guidance: object = ""  input: the model's one line of advice; ""
#                          when it is left out
#   -> dict                returns the hand-over: summary,
#                          findings_compact, external_reference, advice
def compact(work: Work, location: str, chosen: object = (), guidance: object = "") -> dict:
    # chosen, the ids of the findings the model picked, counts only if it is a list or a tuple; anything else becomes an empty tuple, so a wrong reply picks nothing.
    if not isinstance(chosen, (list, tuple)):
        chosen = ()

    # sources keeps one finding per source_url, so each source is counted once.
    #   {...: finding for finding in ...}  a new dict (the brackets are a
    #                                      short for loop)
    #   finding["source_url"]              the key: a later finding with the
    #                                      same url takes the place
    sources = {finding["source_url"]: finding for finding in work.findings}

    # years is the year of every finding, sorted from oldest to newest.
    #   finding["publication_date"][:4]  the first 4 characters: "2023"
    #   for finding in work.findings     goes through every finding
    #   sorted(...)                      a new list, oldest year first
    years = sorted(finding["publication_date"][:4] for finding in work.findings)

    # known looks up each saved finding by its id.
    #   {finding["id"]: finding ...}  a new dict: 3 -> the finding with id 3
    known = {finding["id"]: finding for finding in work.findings}

    # We start an empty list for the ids the model picked that are real.
    picked_ids = []

    # We go through the ids the model picked, in its order.
    for finding_id in chosen:
        # We keep an id only if it is a whole number (int) and known has a finding with it; the model may send anything.
        if isinstance(finding_id, int) and finding_id in known:
            picked_ids.append(finding_id)

    # dict.fromkeys() keeps each id once, in the order it first came: [3, 1, 3] gives 3, 1.
    unique_ids = dict.fromkeys(picked_ids)

    # We start an empty list for the key findings.
    key = []

    # We go through the ids that are left, one at a time.
    for finding_id in unique_ids:
        # We add the finding with this id, from known.
        key.append(known[finding_id])

    # If the model picked no real id, all the findings are key findings (work.findings), in the order they were saved.
    if not key:
        key = work.findings

    # str(guidance or "") makes the model's guidance a text; a missing one (None) becomes "".
    guidance_text = str(guidance or "")

    # split() cuts the text at every space and line break: a list of its words.
    advice_words = guidance_text.split()

    # " ".join() puts the words back together with single spaces, so the advice is one line.
    advice = " ".join(advice_words)

    # If the subagent stopped early (work.stopped), the advice starts by saying why.
    if work.stopped:
        advice = f"Stopped early: {work.stopped}. {advice}"

    # short_findings will hold the findings the coordinator sees.
    short_findings = []

    # We keep the first MAX_KEY_FINDINGS key findings (key[:MAX_KEY_FINDINGS]), each with only its claim, source_url and publication_date.
    for finding in key[:MAX_KEY_FINDINGS]:
        short_findings.append({
            "claim": finding["claim"],
            "source_url": finding["source_url"],
            "publication_date": finding["publication_date"],
        })

    # We start an empty list for the domains with at least one finding.
    domains_covered = []

    # We go through the subagent's domains in their order.
    for domain in work.domains:
        # If work.saved(domain) counts any finding on it, the domain is covered.
        if work.saved(domain):
            domains_covered.append(domain)

    # We start an empty list for the domains searched to the end with nothing found.
    domains_uncovered = []

    # We go through the subagent's domains in their order.
    for domain in work.domains:
        # A domain is uncovered when work.finished() says it was searched to the end and work.saved() finds nothing: "searched, and nothing there" is a result, not "not searched".
        if work.finished(domain) and not work.saved(domain):
            domains_uncovered.append(domain)

    # We start an empty list for the domains not finished.
    domains_unfinished = []

    # We go through the subagent's domains in their order.
    for domain in work.domains:
        # If work.finished(domain) is False (never searched, or stopped before all was saved), the domain is unfinished.
        if not work.finished(domain):
            domains_unfinished.append(domain)

    # If there are years, temporal_coverage is the first and the last: "2021-2024".
    if years:
        temporal_coverage = f"{years[0]}-{years[-1]}"
    else:
        # If not, temporal_coverage is "".
        temporal_coverage = ""

    # output is the hand-over: a summary code counts, the short findings, the file, and the advice cut to 240 characters; code counts, so the model can't miscount.
    #   len(work.findings)            all the findings in the file: 24
    #   {name: sum(...) for ...}      for each of KINDS, a count of sources
    #   s["source_type"] == kind      True (1) for a source of that kind
    #   textwrap.shorten(advice,...)  the advice cut to 240 characters,
    #                                 " ..." at the end when it was cut
    output = {
        "summary": {
            "total_findings": len(work.findings),
            "domains_covered": domains_covered,
            "domains_uncovered": domains_uncovered,
            "domains_unfinished": domains_unfinished,
            "source_diversity": {name: sum(s["source_type"] == kind for s in sources.values()) for kind, name in KINDS.items()},
            "temporal_coverage": temporal_coverage},
        "findings_compact": short_findings,
        "external_reference": {"storage_location": location},
        "coordinator_guidance": textwrap.shorten(advice, 240, placeholder=" ...")}

    #   Good practice: give hand-overs a fixed compact format and cap their size in code, dropping the least important items first, so the coordinator's context can't grow with the work.

    #   Bad practice: asking in the prompt for "a brief summary" and trusting it: the model's length varies, and summaries grow with the work until the context fills again.

    # Step 3:

    # While tokens(output) is over BUDGET and findings are left, pop() drops the last finding of findings_compact, the least important one: code caps the size, not a request in the prompt.
    #   tokens(output) > BUDGET         the hand-over is over 500 tokens
    #   and output["findings_compact"]  and findings are left to drop
    while tokens(output) > BUDGET and output["findings_compact"]:
        output["findings_compact"].pop()

    # We return the hand-over; total_findings still counts all of them, so the coordinator knows how many the file holds.
    return output
