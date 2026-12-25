"""
Checks that every statement cites real findings, and builds citations.

  - Findings keep their source from the research to the report.
  - The citation comes from stored metadata, never from Claude's text.

Run:
  python -m findings.attribution         scripted replies, no key needed
  python -m findings.attribution --live  real Claude extracts and
                                         combines the findings
"""

from __future__ import annotations

import re

from coordinator.loop import AgentStopped, wrap

INSTRUCTIONS = ("Combine these findings into two to four statements that answer the question. Merge findings that say "
                "the same thing. Use every finding, and list the ids of the findings each statement rests on.")


def percentages(value: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?%", value))


#   Good practice: check in code that each combined statement cites its findings and that its numbers are in them, because merging is where sources get dropped or misplaced.

#   Bad practice: accepting the synthesis draft as written: a statement can keep a number and lose its source, and a whole finding can vanish, with nothing to flag it.

# citation_problems(): says what is wrong with the links between statements and findings, in words the subagent can act on.
#   def citation_problems(...)  makes a function with this name;
#                               synthesise() in synthesis/drafts.py runs
#                               it on each draft
#   statements: list[dict]      input: the draft's statements, [{"text":
#                               "...", "finding_ids": ["F1", "F2"]}, ...]
#   findings: dict              input: the checked findings by id,
#                               {"F1": {...}, "F2": {...}, "F3": {...}}
#   -> list[str]                returns the problems, one text each:
#                               "F3 is not used in any statement"
def citation_problems(statements: list[dict], findings: dict) -> list[str]:
    # Step 5:

    # We start cited as an empty set; it will hold every finding id that some statement cites, each once.
    cited = set()

    # We go through the statements one by one.
    for statement in statements:
        # We add each id the statement cites to cited (a set keeps one copy of an id that two statements cite).
        for finding_id in statement["finding_ids"]:
            cited.add(finding_id)

    # We start problems as an empty list; it gets one line for every link that is wrong.
    problems = []

    # We go through the statements again, to find those with no source.
    for statement in statements:
        # If a statement has no finding_ids, it has no source at all, so we add a problem line that quotes its text.
        if not statement["finding_ids"]:
            problems.append(f"no finding given for: {statement['text']}")

    # We keep the ids that are cited but are not in findings: made up, or mistyped. sorted() puts them in order.
    #   set(findings)          the ids of the findings: {"F1", "F2", "F3"}
    #   cited - set(findings)  the cited ids that are not among them
    #   sorted(...)            those ids as a list, in order: ["F4"]
    unknown_ids = sorted(cited - set(findings))

    # We add one problem line for each of those ids.
    for finding_id in unknown_ids:
        problems.append(f"{finding_id} does not exist")

    # A percentage must be in an excerpt that its statement cites: this catches a wrong source, and an average nobody published.
    for statement in statements:
        # We start an empty list for the evidence of the findings this statement cites.
        evidence_texts = []

        # We go through the ids the statement cites.
        for finding_id in statement["finding_ids"]:
            # If the id is a real finding, we add its evidence; an unknown id was already reported above.
            if finding_id in findings:
                evidence_texts.append(findings[finding_id]["content"]["evidence"])

        # We join those excerpts into one text, excerpts, with a space between them.
        excerpts = " ".join(evidence_texts)

        # If the statement cites nothing, we go on to the next one: it was reported above, and there are no excerpts to compare with.
        if not statement["finding_ids"]:
            continue

        # percentages() finds the numbers with a % sign in the statement's text: {"25%"}.
        statement_percentages = percentages(statement["text"])

        # We find the percentages of the cited excerpts the same way.
        cited_percentages = percentages(excerpts)

        # stray keeps the statement's percentages that no cited excerpt has (other links between words and sources still need a reader).
        stray = statement_percentages - cited_percentages

        # If there are stray percentages, the statement says something its sources don't, so we report it.
        if stray:
            # We put the stray percentages in order and join them with commas: "20%, 28%".
            #   sorted(stray)   the percentages as a list, in order
            #   ", ".join(...)  one text, a comma between them
            stray_text = ", ".join(sorted(stray))

            # We add a problem line: the stray percentages, then the statement's text.
            problems.append(f"{stray_text} is not in the cited findings: {statement['text']}")

    # We start an empty list for the findings that no statement uses: their source would drop out of the report.
    unused = []

    # We go through the ids of the findings, in their order.
    for finding_id in findings:
        # If no statement cites the id, we add a problem line for it.
        if finding_id not in cited:
            unused.append(f"{finding_id} is not used in any statement")

    # We return all problems together: the ones found above, then the unused findings (+ makes a new list).
    return problems + unused


#   Good practice: build citations in code from stored metadata and let the model choose only the id, so it can't invent a source or a date.

#   Bad practice: letting the model type the source and date into its text: a wrong date, or a study that doesn't exist, looks exactly like a real citation.

# cite(): writes the citation of one finding from its stored metadata.
#   def cite(...)  makes a function with this name; main() below and
#                  render() in synthesis/report.py call it
#   finding: dict  input: one checked finding, with its "metadata":
#                  {"source": "council-staff-survey.pdf",
#                  "published": "2025-01-20"}
#   -> str         returns "council-staff-survey.pdf, 2025-01-20"
def cite(finding: dict) -> str:
    # Step 6:

    # We take the metadata that Research.add() checked and stored with the finding.
    metadata = finding["metadata"]

    # We read the source: the address or file name, as the tool gave it.
    source = metadata["source"]

    # We read the published date, which is None when the source states none.
    published = metadata["published"]

    # If there is no date (None or an empty text), we write "no date" in its place, so a missing date is never made up.
    if not published:
        return f"{source}, no date"

    # We return the source and its published date: "council-staff-survey.pdf, 2025-01-20".
    return f"{source}, {published}"


def main() -> None:
    from claude_env import get_client
    from demo import findings_replies as demo
    from demo.checks import check
    from explain import explained
    from findings.collect import collect, not_in_source
    from findings.schema import STATEMENTS_SCHEMA
    from synthesis.drafts import synthesise

    say = explained({
        1: "What was found and where it came from are separate fields, so rewording a claim can't touch its source.",
        2: "A schema makes sure there is an excerpt, not that it is real. So code looks for each one in the source it names.",
        3: "From here on agents name a finding by its id. Code keeps the address and the date, so no agent can change them.",
        4: "The synthesis subagent starts empty and has no tools, so it gets the findings whole, with their ids.",
        5: "Sources get lost when findings are combined. So code checks every draft, and one with problems goes back once.",
        6: "Code writes each source from the saved address and date. Claude only chose the id, so it couldn't make a source up.",
    })
    client = get_client(demo.SCRIPT)
    say("[1] each finding: content {claim, evidence}\n                  metadata {source, published}")
    research = collect(client, demo.BRIEFS)
    findings = research.findings
    for e in research.failed:
        say(f"[2] no findings from {e['agent']}: {e['failure_type']}")
    for bad, reason in research.rejected:
        say(f"[2] rejected: \"{bad['content']['claim']}\"\n      {bad['metadata']['source']}: {reason}")
    say(f"[2] {len(findings)} finding(s) match their source, {len(research.rejected)} rejected")
    for fid, f in findings.items():
        say(f"[3] {fid} {f['content']['claim']}")

    drafts = synthesise(client, demo.QUESTION, findings, INSTRUCTIONS, STATEMENTS_SCHEMA, citation_problems)
    for n, (statements, problems) in enumerate(drafts, 1):
        say(f"[4] draft {n}: {len(statements)} statements from {len(findings)} findings")
        say("[5]   " + ("\n      ".join(problems) or "all findings used, all percentages match their source"))

    statements, problems = drafts[-1]
    say("[6] report")
    for s in statements:
        print(wrap(s["text"], 6))
        for i in s["finding_ids"]:
            print(f"        [{i}] {cite(findings[i]) if i in findings else 'unknown'}")

    # complete stays True only if there are findings and every value in each one's content and metadata is filled in.
    complete = bool(findings)
    for f in findings.values():
        # all(part.values()) is False at the first empty value, and the search stops there.
        for part in (f["content"], f["metadata"]):
            if not all(part.values()):
                complete = False
                break
        if not complete:
            break
    check("every finding has a claim, excerpt, source and publication date", complete)
    check("a made-up excerpt is caught, a real one is accepted",
          bool(not_in_source(demo.MADE_UP)) and not not_in_source(demo.MENTORING))
    check("every statement in the report has a source",
          bool(statements) and all(s["finding_ids"] for s in statements))
    check("every finding is used, every percentage is in a finding cited for it", not problems)


if __name__ == "__main__":
    try:
        main()
    except AgentStopped as exc:  # real Claude can refuse, or run out of tokens
        raise SystemExit(f"No answer: {exc}")
