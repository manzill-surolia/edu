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
    # Step 6: Stop synthesis hallucinating intermediate claims without evidence: follow each claim back to its findings.
    #
    #   The first draft said "trials finish sooner and cost less", which reads well, but no finding says it: it is synthesis's own idea, and a reader would take it for research.
    #
    #   Good practice: reject every claim in Claude's draft that cites no real finding id, or holds a number its findings don't have, however well it reads.
    #   Bad practice: publishing a draft because it reads well: Claude can draw its own conclusion from two findings and state it as if a source had said it.
    #
    #   The fix refuses a claim whose ids lead to no finding, or that has a number its findings don't have: unbacked(entry, findings) checks each claim of the draft.
    # supporting_findings and contradicting_findings hold ids such as F1, the only link from a claim to its sources.
    claim, behind, against = entry["claim"], entry["supporting_findings"], entry["contradicting_findings"]
    # A claim with no supporting finding is refused, however well it reads.
    if not behind:
        return [f'no finding behind "{claim}"']
    # An id that is not in findings was made up, and one id can't both support and contradict the same claim.
    if unknown := [i for i in behind + against if i not in findings]:
        return [f'{", ".join(unknown)} is no finding: "{claim}"']
    if both := [i for i in behind if i in against]:
        return [f'{", ".join(both)} can\'t support and contradict "{claim}"']
    # Every number of the claim must be in the claims or excerpts of its findings, so no figure is added on the way.
    known = " ".join(f"{findings[i]['claim']} {findings[i]['evidence_excerpt']}" for i in behind + against)
    if extra := numbers(claim) - numbers(known):
        return [f'the number {", ".join(sorted(extra))} is in no finding behind "{claim}"']
    return []


def write(draft: Draft, findings: dict[str, dict]) -> list[str]:
    """The report, one text per claim: the claim, its sources, how many there are, and what they disagree on."""
    blocks = []
    for entry in draft.claims:
        yes, no = (ranked(entry[side], findings) for side in ("supporting_findings", "contradicting_findings"))
        # Step 7: Organize by credibility and show both with publication dates and source types: code writes the sources.
        #
        #   For "blockchain reduces trial enrollment time" there are a journal of 2024 and a start-up's undated advert, and against it a study of 2022; a reader needs all three, with kind and date, to judge the claim.
        #
        #   Good practice: write each claim's sources in code from the findings, most credible first, with type and date, and flag conflicts, so the reader can weigh the claim.
        #   Bad practice: asking Claude to settle conflicting sources in prose: the opposing study and the dates drop out, and an advert reads like peer-reviewed research.
        #
        #   The fix writes each source of a claim from its finding, the most credible first, with a CONFLICT line when findings disagree: write(draft, findings) does it for every claim.
        # evidence(f) shows each finding's kind, date, url, title and excerpt, for and against, in the order that ranked(ids, findings) gave.
        lines = [f"- {entry['claim']}", *(f"  for: {evidence(f)}" for f in yes), *(f"  against: {evidence(f)}" for f in no)]
        # When a finding contradicts the claim, dates(findings) sets both sides' dates side by side, so an old result is told from a new one.
        lines += [f"  CONFLICT: for {dates(yes)}; against {dates(no)}"] if no else []
        # Counter counts the kinds of source, each url once, and CREDIBILITY lists them in order, peer_reviewed first.
        kinds = Counter({f["source_url"]: f["source_type"] for f in yes + no}.values())
        count = ", ".join(f"{kinds[kind]} {kind}" for kind in CREDIBILITY if kind in kinds)
        # The claim's block ends with that count and the confidence_assessment from synthesis.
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
    # Step 8: Check that developers can reconstruct claim-to-source mappings: count the claims that name a source.
    #
    #   When developers asked where "blockchain reduces trial enrollment time" came from, the report before the fix named none of the 5 sources that were read, so nobody could say.
    #
    #   Good practice: measure how many claims in a report name a source a subagent really read, before and after a change, so you know the fix worked.
    #   Bad practice: counting any url in the text as a source: Claude can write a plausible url it never read, so the number looks good while the trail is broken.
    #
    #   The fix is one count for the prose report and for the report of findings, so the two can be compared: traced(claims, sources) counts them.
    # named_in(claim, sources) looks for the url or title of a source that a subagent really read, so a made-up url doesn't count.
    return sum(bool(named_in(claim, sources)) for claim in claims)
