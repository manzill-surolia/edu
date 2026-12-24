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

# We define citation_problems(): it returns what is wrong with the links between statements and findings, as a list of texts the subagent can act on (-> list).
def citation_problems(statements: list[dict], findings: dict) -> list[str]:
    # Step 5:

    # cited is the set of every finding id that some statement cites (the braces are a short double for loop).
    cited = {i for s in statements for i in s["finding_ids"]}

    # A statement with no finding_ids has no source at all, so it gets a problem line (the brackets are a short for loop).
    problems = [f"no finding given for: {s['text']}" for s in statements if not s["finding_ids"]]

    # An id that is not in findings was made up, or mistyped: cited - set(findings) keeps those ids, sorted.
    problems += [f"{i} does not exist" for i in sorted(cited - set(findings))]

    # A percentage must be in an excerpt that its statement cites: this catches a wrong source, and an average nobody published.
    for s in statements:
        # We join the evidence of every real finding the statement cites into one text, excerpts.
        excerpts = " ".join(findings[i]["content"]["evidence"] for i in s["finding_ids"] if i in findings)

        # percentages(value) finds the numbers with a % sign; `:=` keeps in stray those of the statement that no excerpt has (other links between words and sources still need a reader).
        if s["finding_ids"] and (stray := percentages(s["text"]) - percentages(excerpts)):
            problems.append(f"{', '.join(sorted(stray))} is not in the cited findings: {s['text']}")

    # Last, a finding that no statement uses is a problem too, since its source would drop out of the report; we return all problems together.
    return problems + [f"{i} is not used in any statement" for i in findings if i not in cited]


#   Good practice: build citations in code from stored metadata and let the model choose only the id, so it can't invent a source or a date.

#   Bad practice: letting the model type the source and date into its text: a wrong date, or a study that doesn't exist, looks exactly like a real citation.

# We define cite(): it writes the citation of one finding from its stored metadata, as text (-> str).
def cite(finding: dict) -> str:
    # Step 6:

    # We return the source and the published date from the metadata, or 'no date' when published is empty.
    return f"{finding['metadata']['source']}, {finding['metadata']['published'] or 'no date'}"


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
