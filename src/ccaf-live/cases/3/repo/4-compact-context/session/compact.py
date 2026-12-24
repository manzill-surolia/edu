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


# We define compact(): it builds the hand-over in the format of .claude/schemas/subagent_output_compact.json, as a dict (-> dict); location is the file with everything.
def compact(work: Work, location: str, chosen: object = (), guidance: object = "") -> dict:
    # chosen, the ids of the findings the model picked, counts only if it is a list or a tuple; anything else becomes an empty tuple.
    chosen = chosen if isinstance(chosen, (list, tuple)) else ()

    # sources keeps one finding per source_url, so each source is counted once.
    sources = {finding["source_url"]: finding for finding in work.findings}

    # years is the year of every finding (the first 4 characters of publication_date), sorted from oldest to newest.
    years = sorted(finding["publication_date"][:4] for finding in work.findings)

    # known looks up each saved finding by its id.
    known = {finding["id"]: finding for finding in work.findings}

    # key is the chosen findings, each once (dict.fromkeys) and only whole-number ids that known has; if none is left, all the findings (`or`).
    key = [known[n] for n in dict.fromkeys(n for n in chosen if isinstance(n, int) and n in known)] or work.findings

    # split() and join() turn the model's guidance into one line with single spaces; str(guidance or "") makes a missing one "".
    advice = " ".join(str(guidance or "").split())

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

    # output is the hand-over: a summary code counts (findings, domains covered, uncovered, unfinished, KINDS, years), the short findings, the file, and the advice cut to 240 characters by textwrap.shorten.
    output = {
        "summary": {
            "total_findings": len(work.findings),
            "domains_covered": [d for d in work.domains if work.saved(d)],
            "domains_uncovered": [d for d in work.domains if work.finished(d) and not work.saved(d)],
            "domains_unfinished": [d for d in work.domains if not work.finished(d)],
            "source_diversity": {name: sum(s["source_type"] == kind for s in sources.values()) for kind, name in KINDS.items()},
            "temporal_coverage": f"{years[0]}-{years[-1]}" if years else ""},
        "findings_compact": short_findings,
        "external_reference": {"storage_location": location},
        "coordinator_guidance": textwrap.shorten(advice, 240, placeholder=" ...")}

    #   Good practice: give hand-overs a fixed compact format and cap their size in code, dropping the least important items first, so the coordinator's context can't grow with the work.

    #   Bad practice: asking in the prompt for "a brief summary" and trusting it: the model's length varies, and summaries grow with the work until the context fills again.

    # Step 3:

    # While tokens(output) is over BUDGET and findings are left, pop() drops the last finding of findings_compact, the least important one.
    while tokens(output) > BUDGET and output["findings_compact"]:
        output["findings_compact"].pop()

    # total_findings still counts all of them, so the coordinator knows how many the file holds.
    return output
