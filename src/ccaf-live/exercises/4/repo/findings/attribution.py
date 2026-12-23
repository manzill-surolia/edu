"""
E4.3 · Findings that keep their source
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Subagents return structured findings, with the content (claim,
    excerpt) apart from the metadata (source address or document name,
    publication date).
  - The synthesis subagent gets that structure whole, and must say which
    findings each of its statements rests on.
  - Attribution gets lost in the steps that summarise, so that is where
    you check for it.

KEY IDEAS
  - After the research step, Claude only names a finding by its id.
    The researchers' address and date are checked against the source
    once (Step 2); then code gives out the ids and writes the citation
    from the stored metadata, so no later model retypes them.
  - Distractor: "ask the synthesis subagent to add the sources at the
    end". Wrong: if it was given prose without sources, it has to guess,
    and can invent one.
  - Distractor: "each subagent returns a short prose summary, to save
    tokens". Wrong: the link between claim and source is lost in exactly
    that step.
  - Distractor: "the output matches the JSON schema, so the sources are
    right". Wrong: a schema checks that the field is there, not that its
    content is true.

RUN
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


def citation_problems(statements: list[dict], findings: dict) -> list[str]:
    """What is wrong with the links between statements and findings, in words the subagent can act on."""
    # Step 5: Code checks the links: every statement rests on findings that exist, and every finding is used.
    # A percentage must also be in an excerpt the statement cites. That catches one filed under the wrong source,
    # and averages nobody published. Only numbers with a % sign are checked; other wrong links need a reader.
    cited = {i for s in statements for i in s["finding_ids"]}
    problems = [f"no finding given for: {s['text']}" for s in statements if not s["finding_ids"]]
    problems += [f"{i} does not exist" for i in sorted(cited - set(findings))]
    for s in statements:
        excerpts = " ".join(findings[i]["content"]["evidence"] for i in s["finding_ids"] if i in findings)
        if s["finding_ids"] and (stray := percentages(s["text"]) - percentages(excerpts)):
            problems.append(f"{', '.join(sorted(stray))} is not in the cited findings: {s['text']}")
    return problems + [f"{i} is not used in any statement" for i in findings if i not in cited]


def cite(finding: dict) -> str:
    # Step 6: The citation comes from the stored metadata, not from the model's text. Claude chose the id;
    # it never had to retype the address or the date.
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

    check("every finding has a claim, excerpt, source and publication date", bool(findings) and all(
        value for f in findings.values() for part in (f["content"], f["metadata"]) for value in part.values()))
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
