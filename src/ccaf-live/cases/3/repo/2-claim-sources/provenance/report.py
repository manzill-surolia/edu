"""
The report: every claim leads to findings, every source written by code.

Synthesis returns claims and the ids of the findings behind them.
  - This file checks that draft.
  - It writes the sources under each claim.
  - It counts how many claims of a report lead to a source.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from provenance.contract import an_object, misfits, numbers, rows, tidy

LEVEL = {"type": "string", "enum": ["high", "medium", "low"]}
IDS = {"type": "array", "items": {"type": "string"}}
CLAIM = an_object(
    claim={"type": "string", "minLength": 1, "description": "One fact, in the words of its findings"},
    supporting_findings=IDS | {"description": "Ids of the findings that say so"},
    contradicting_findings=IDS | {"description": "Ids of the findings that say otherwise. Empty when none does"},
    confidence_assessment=LEVEL | {"description": "How well all its findings together support the claim"})
DRAFT = an_object(
    claims={"type": "array", "items": CLAIM},
    coverage_gaps={"type": "array", "items": {"type": "string"}, "description": "Questions that no finding answers"})
# The most credible kind of source comes first.
CREDIBILITY = ("peer_reviewed", "regulatory", "industry_report", "white_paper", "news", "other")


@dataclass
class Draft:
    """A checked draft: the claims that hold, and what is wrong with the rest."""
    claims: list[dict] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)  # the words of claims that don't hold
    unplaced: list[str] = field(default_factory=list)  # ids of findings that no claim names
    gaps: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def read_draft(text: str, findings: dict[str, dict]) -> Draft:
    """`findings`: id -> finding. A reply that isn't a draft gives a draft without claims."""
    draft = Draft(gaps=[gap for gap in rows(text, "coverage_gaps") or [] if isinstance(gap, str) and gap.strip()])
    for entry in map(tidy, rows(text, "claims") or []):
        wrong = misfits(entry, CLAIM) or unbacked(entry, findings)
        draft.problems += wrong
        if wrong:
            draft.refused.append(str(entry.get("claim") if isinstance(entry, dict) else entry))
        else:
            draft.claims.append(entry)
    placed = {i for entry in draft.claims for i in entry["supporting_findings"] + entry["contradicting_findings"]}
    draft.unplaced = [i for i in findings if i not in placed]
    draft.problems += [f"{i} is in no claim: {findings[i]['claim']}" for i in draft.unplaced]
    return draft


def unbacked(entry: dict, findings: dict[str, dict]) -> list[str]:
    # Step 6: Follow each claim back to its findings.
    #   Why: a claim that names none is synthesis's own idea.
    #   - However well it reads.
    #   - A finding in no claim (above) counts too: a lost side of a conflict.
    claim, behind, against = entry["claim"], entry["supporting_findings"], entry["contradicting_findings"]
    if not behind:
        return [f'no finding behind "{claim}"']
    if unknown := [i for i in behind + against if i not in findings]:
        return [f'{", ".join(unknown)} is no finding: "{claim}"']
    if both := [i for i in behind if i in against]:
        return [f'{", ".join(both)} can\'t support and contradict "{claim}"']
    known = " ".join(f"{findings[i]['claim']} {findings[i]['evidence_excerpt']}" for i in behind + against)
    if extra := numbers(claim) - numbers(known):
        return [f'the number {", ".join(sorted(extra))} is in no finding behind "{claim}"']
    return []


def write(draft: Draft, findings: dict[str, dict]) -> list[str]:
    """The report, one text per claim: the claim, its sources, how many there are, and what they disagree on."""
    blocks = []
    for entry in draft.claims:
        yes, no = (ranked(entry[side], findings) for side in ("supporting_findings", "contradicting_findings"))
        # Step 7: Write the sources in code, from the findings.
        #   Why: then no url, date or excerpt is ever typed again.
        #   - The most credible source comes first.
        #   - Sources that disagree stay under one claim, with both sides' dates.
        lines = [f"- {entry['claim']}", *(f"  for: {evidence(f)}" for f in yes), *(f"  against: {evidence(f)}" for f in no)]
        lines += [f"  CONFLICT: for {dates(yes)}; against {dates(no)}"] if no else []
        kinds = Counter({f["source_url"]: f["source_type"] for f in yes + no}.values())  # a source counts once
        count = ", ".join(f"{kinds[kind]} {kind}" for kind in CREDIBILITY if kind in kinds)
        blocks.append("\n".join([*lines, f"  {count}; confidence: {entry['confidence_assessment']}"]))
    return blocks


def left_over(draft: Draft, findings: dict[str, dict]) -> list[str]:
    """What the claims of the report don't show. The reader gets it too, so nothing is lost without a word."""
    lines = [f"In no claim: {findings[i]['claim']}\n  source: {evidence(findings[i])}" for i in draft.unplaced]
    lines += [f"Taken out, not backed by the findings: {words}" for words in draft.refused]
    return lines + [f"Not covered: {gap}" for gap in draft.gaps]


def ranked(ids: list[str], findings: dict[str, dict]) -> list[dict]:
    """The findings behind these ids, the most credible first, then the newest."""
    chosen = sorted((findings[i] for i in dict.fromkeys(ids)), key=lambda f: f["publication_date"] or "", reverse=True)
    return sorted(chosen, key=lambda f: CREDIBILITY.index(f["source_type"]))


def evidence(f: dict) -> str:
    """One source as the report shows it: its kind, date and url, its title, and the words that back the claim."""
    return (f'{f["source_type"]}, {f["publication_date"] or "no date"}, {f["source_url"]}\n'
            f'    {f["source_document_name"]}\n    "{f["evidence_excerpt"]}"')


def dates(findings: list[dict]) -> str:
    return ", ".join(dict.fromkeys(f["publication_date"] or "no date" for f in findings))


def named_in(text: str, sources: dict[str, dict]) -> list[str]:
    """The sources that a text names, by url or by title."""
    return [url for url, source in sources.items() if url in text or source["title"] in text]


def traced(claims: list[str], sources: dict[str, dict]) -> int:
    # Step 8: Ask of every claim: where does this come from?
    #   Why: that is what a reader asks.
    #   - Traced: it names a source that a subagent really read.
    #   - The same count works for prose and for a report of findings.
    return sum(bool(named_in(claim, sources)) for claim in claims)
