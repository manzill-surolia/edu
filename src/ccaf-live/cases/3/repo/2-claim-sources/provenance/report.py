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

# A Finding is one claim with its source: claim, evidence_excerpt, source_url and the rest.
Finding = dict

# FindingsById leads from a finding's id, "F1", to the Finding.
FindingsById = dict[str, Finding]

# A Source is what a tool returned for one url: its title, date and text.
Source = dict

# Sources leads from a url to its Source: every source a subagent read.
Sources = dict[str, Source]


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


#   Good practice: reject every claim in the model's draft that cites no real finding id, or holds a number its findings don't have, however well it reads.

#   Bad practice: publishing a draft because it reads well: the model can draw its own conclusion from two findings and state it as if a source had said it.

# unbacked(): says why one claim of the draft is not backed by its findings; an empty list means it holds.
#   def unbacked(...)       makes a function with this name; read_draft()
#                           runs it on each claim of a draft
#   entry: dict             input: one claim of the draft, with
#                           "supporting_findings": ["F1", "F2"]
#   findings: FindingsById  input: the findings by id, "F1" -> its Finding
#   -> list[str]            returns the problems:
#                           ['no finding behind "Trials finish sooner"']
def unbacked(entry: dict, findings: FindingsById) -> list[str]:
    # Step 6:

    # We take the claim's words.
    claim = entry["claim"]

    # behind holds the ids of the findings that support the claim.
    behind = entry["supporting_findings"]

    # against holds the ids of the findings that contradict it.
    against = entry["contradicting_findings"]

    # A claim with no supporting finding is refused, however well it reads: the model may have drawn it from nothing.
    if not behind:
        return [f'no finding behind "{claim}"']

    # unknown will hold the ids that are not in findings.
    unknown = []

    # We go through the ids that support the claim, then those that contradict it.
    for finding_id in behind + against:
        # An id that is not in findings was made up by the model, so we note it.
        if finding_id not in findings:
            unknown.append(finding_id)

    # If an id was made up, the claim is refused.
    #   ", ".join(unknown)  the made-up ids in one text: "F9, F12"
    if unknown:
        return [f'{", ".join(unknown)} is no finding: "{claim}"']

    # both will hold the ids that both support and contradict the claim.
    both = []

    # We go through the ids that support the claim.
    for finding_id in behind:
        # An id that also contradicts it goes into both.
        if finding_id in against:
            both.append(finding_id)

    # One id can't both support and contradict the same claim, so such a claim is refused.
    if both:
        return [f'{", ".join(both)} can\'t support and contradict "{claim}"']

    # parts will hold the claim and excerpt of each finding behind or against the claim.
    parts = []

    # We go through the ids that support the claim, then those that contradict it.
    for finding_id in behind + against:
        # We add the finding's claim and its evidence_excerpt as one text.
        #   findings[finding_id]  the Finding with this id
        #   ['claim']             its fact in one sentence
        #   ['evidence_excerpt']  the source's own words
        parts.append(f"{findings[finding_id]['claim']} {findings[finding_id]['evidence_excerpt']}")

    # We join those texts into one text, known, with a space between them.
    known = " ".join(parts)

    # numbers() finds the numbers of the claim and of known; the ones only the claim has are left in extra.
    #   numbers(claim)  the numbers in the claim: {"30"}
    #   - numbers(...)  takes away those that known has too
    extra = numbers(claim) - numbers(known)

    # Every number of the claim must be in known, so no figure is added on the way; a claim with an extra number is refused.
    #   sorted(extra)   the extra numbers in order
    #   ", ".join(...)  in one text: "30, 40"
    if extra:
        return [f'the number {", ".join(sorted(extra))} is in no finding behind "{claim}"']

    # Nothing is wrong, so we return an empty list.
    return []


# write(): writes the report, one text per claim: the claim, its sources, how many there are, and what they disagree on.
#   def write(...)          makes a function with this name; merge() in
#                           coordinator/pipeline.py runs it
#   draft: Draft            input: the checked draft, with its claims
#   findings: FindingsById  input: the findings by id, "F1" -> its Finding
#   -> list[str]            returns one text per claim:
#                           "- Blockchain reduces trial enrollment time..."
def write(draft: Draft, findings: FindingsById) -> list[str]:
    # blocks will hold one text per claim.
    blocks = []

    # We go through the claims that hold, one by one.
    for entry in draft.claims:
        # ranked() puts the supporting findings (yes) in order, the most credible first, then the newest.
        yes = ranked(entry["supporting_findings"], findings)

        # ranked() does the same for the contradicting findings (no).
        no = ranked(entry["contradicting_findings"], findings)

        #   Good practice: write each claim's sources in code from the findings, most credible first, with type and date, and flag conflicts, so the reader can weigh the claim.

        #   Bad practice: asking the model to settle conflicting sources in prose: the opposing study and the dates drop out, and an advert reads like peer-reviewed research.

        # Step 7:

        # The block starts with the claim: "- Blockchain reduces trial enrollment time".
        lines = [f"- {entry['claim']}"]

        # We go through the supporting findings, the most credible first.
        for finding in yes:
            # Each gets a "for:" line, which evidence() writes: its kind, date, url, title and excerpt.
            lines.append(f"  for: {evidence(finding)}")

        # We go through the contradicting findings.
        for finding in no:
            # Each gets an "against:" line, written by evidence() too.
            lines.append(f"  against: {evidence(finding)}")

        # When a finding contradicts the claim, dates() sets both sides' dates side by side, so an old result is told from a new one.
        if no:
            lines += [f"  CONFLICT: for {dates(yes)}; against {dates(no)}"]

        # by_url will lead from each source's url to its kind (source_type).
        by_url = {}

        # We go through all the findings of the claim, those for it and those against it.
        for finding in yes + no:
            # A url that comes twice is one source, so the dict keeps one entry per source_url.
            by_url[finding["source_url"]] = finding["source_type"]

        # Counter counts the kinds of source, each url once: {"peer_reviewed": 2, "other": 1}.
        kinds = Counter(by_url.values())

        # parts will hold each kind with its count.
        parts = []

        # CREDIBILITY lists the kinds in order, peer_reviewed first.
        for kind in CREDIBILITY:
            # A kind that this claim's sources have is written with its count: "2 peer_reviewed".
            if kind in kinds:
                parts.append(f"{kinds[kind]} {kind}")

        # We join the parts into one text: "2 peer_reviewed, 1 news".
        count = ", ".join(parts)

        # The block's last line has that count and the confidence_assessment from synthesis.
        last = f"  {count}; confidence: {entry['confidence_assessment']}"

        # "\n".join puts the lines one under another, the last line at the end.
        #   [*lines, last]  a new list: the lines, then last
        block = "\n".join([*lines, last])

        # We add the claim's block to blocks.
        blocks.append(block)

    # We return the blocks, one per claim.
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


#   Good practice: measure how many claims in a report name a source a subagent really read, before and after a change, so you know the fix worked.

#   Bad practice: counting any url in the text as a source: the model can write a plausible url it never read, so the number looks good while the trail is broken.

# traced(): counts how many claims of a report name a source that a subagent really read.
#   def traced(...)    makes a function with this name; Outcome.count()
#                      in coordinator/pipeline.py runs it
#   claims: list[str]  input: the report, one text per claim
#   sources: Sources   input: every source a subagent read, by url
#   -> int             returns the number of traced claims: 3
def traced(claims: list[str], sources: Sources) -> int:
    # Step 8:

    # names_a_source will hold, for each claim, whether it names a source.
    names_a_source = []

    # We go through the claims of the report.
    for claim in claims:
        # named_in() finds the sources this claim names, by url or by title.
        named = named_in(claim, sources)

        # bool() says whether it names any: True or False goes into names_a_source.
        names_a_source.append(bool(named))

    # sum() adds them up: True counts as 1, False as 0.
    return sum(names_a_source)
