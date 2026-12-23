"""
E4.5 · Two credible sources disagree, and the report keeps both
Exercise 4 · Design and Debug a Multi-Agent Research Pipeline

WHAT THE EXAM TESTS
  - When credible sources give different numbers, the report shows both, each with its source and date.
  - It says what may explain the difference: another date, another group of people, another way of measuring.
  - Readers can see which findings are well established and which are contested.

EXAM TRAP
  Picking the newer number, picking the "better" source, or averaging the two. Each hides the disagreement, and
  the reader can't tell that a choice was made.

RUN
  python step5_conflicts.py          scripted replies, no key needed
  python step5_conflicts.py --live   real Claude combines the conflicting sources
"""

from __future__ import annotations

import textwrap

from claude_env import get_client, reply, tool_use
from step1_coordinator import check
from step3_findings import (MENTORING, READ_BOTH, STRING, SURVEY, TRIAL, as_json, citation_problems, cite, finding, listing,
                            obj, percentages, research, synthesise)

QUESTION = "What does working from home change: resignations, output on service desks, and the mentoring of new starters?"
# The briefs ask for the figure and for who was measured. Without those, synthesis sees that two numbers differ
# but has nothing to explain it with.
BRIEFS = [
    ("web-search", "Two topics, one search each: hybrid work and resignations; fully remote work and tickets closed per hour. "
                   "Return one finding per study, also when studies disagree. Put the figure in the claim and in the excerpt, and "
                   "say in the claim who was measured."),
    ("document-analyst", "Read council-staff-survey.pdf and mentoring-review.pdf. Return what they say about resignations and "
                         "about the mentoring of new starters, one finding per claim, with the figure in the excerpt."),
]

# Step 2: Every statement needs a status, so Claude has to decide whether the sources agree. `difference` is
# where a contested statement explains itself; it is null for the others.
SECTIONS = {"established": "WELL ESTABLISHED (two or more sources agree)", "contested": "CONTESTED (sources disagree)",
            "single_source": "ONE SOURCE ONLY"}
STATUS_SCHEMA = obj(statements=listing(obj(
    text=STRING,
    status={"type": "string", "enum": list(SECTIONS)},
    finding_ids=listing(STRING),
    difference={"type": ["string", "null"], "description": "Contested only: what may explain the different figures"})))
INSTRUCTIONS = ("Combine these findings into one statement per topic, and give each a status. established: two or more sources "
                "point the same way. contested: sources point different ways; give every figure, choose none, don't average, and say in "
                "`difference` how the studies differ (who was measured, how, when). single_source: only one source. Use every "
                "finding. Repeat each percentage from the excerpts you cite. Leave addresses out: the ids carry them.")


def report_problems(statements: list[dict], findings: dict) -> list[str]:
    # Step 3: The rules that code can check. A finding nobody cites, or a figure missing from the text, is how a
    # quiet choice between two sources shows up; a figure from no source is an average. Whether two sources
    # truly disagree is Claude's judgement.
    problems = citation_problems(statements, findings)
    for s in statements:
        cited = [findings[i] for i in s["finding_ids"] if i in findings]
        dropped = set().union(*(percentages(f["content"]["evidence"]) for f in cited)) - percentages(s["text"])
        if dropped:
            problems.append(f"figure left out ({', '.join(sorted(dropped))}): {s['text']}")
        if s["status"] != "single_source" and len({f["metadata"]["source"] for f in cited}) < 2:
            problems.append(f"{s['status']} needs two sources: {s['text']}")
        if s["status"] == "contested" and not s["difference"]:
            problems.append(f"contested, but the difference is not explained: {s['text']}")
    return problems


def render(statements: list[dict], findings: dict) -> None:
    # Step 4: One section per status, so a reader sees how firm a statement is before reading it. Contested
    # figures are listed side by side, each with its own source and date.
    print("[4] report")
    for status, heading in SECTIONS.items():
        group = [s for s in statements if s["status"] == status]
        if group:
            print(f"  {heading}")
        for s in group:
            print(f"    {s['text']}")
            for i in s["finding_ids"]:
                f = findings.get(i)
                figures = ", ".join(sorted(percentages(f["content"]["evidence"]))) if f else "?"
                print(f"      {figures or 'no figure'}: {cite(f) if f else i}")
            if s["difference"]:
                print(textwrap.fill(f"Why they may differ: {s['difference']}", 56, initial_indent="      ", subsequent_indent="      "))


# ---- Scripted Claude ----
UP = finding("Volunteers closed 9% more tickets per hour after moving to fully remote work.",
             "Support agents who moved from the office to fully remote work closed 9% more tickets per hour than before the move",
             "https://example.com/reports/remote-output", "2024-11-18")
DOWN = finding("On 40 service desks, agents assigned to remote work closed 6% fewer tickets per hour.",
               "fully remote agents closed 6% fewer tickets per hour than office agents",
               "https://example.org/data/service-desk-panel", "2025-06-02")
RESIGN = {"text": "Staff who work at home two days a week resign less often: 28% less in a trial, 25% less in a staff survey.",
          "status": "established", "finding_ids": ["F1", "F4"], "difference": None}
FEEDBACK = {"text": "New starters in fully remote teams received 20% less written feedback in their first six months.",
            "status": "single_source", "finding_ids": ["F5"], "difference": None}
PICKED_ONE = {"text": "Fully remote agents close 9% more tickets per hour.", "status": "established", "finding_ids": ["F2"],
              "difference": None}
KEPT_BOTH = {"text": "Output of fully remote agents: one study found 9% more tickets per hour, another 6% fewer.",
             "status": "contested", "finding_ids": ["F2", "F3"],
             "difference": "The 9% compares volunteers with themselves before the move. The 6% compares remote and office agents whose "
                           "employer chose the location."}
SCRIPT = [
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"}),
          tool_use("w2", "search_web", {"query": "fully remote tickets per hour"})),
    as_json(findings=[TRIAL, UP, DOWN]),
    READ_BOTH,
    as_json(findings=[SURVEY, MENTORING]),
    as_json(statements=[RESIGN, PICKED_ONE, FEEDBACK]),  # the draft that quietly picks one of the two numbers
    as_json(statements=[RESIGN, KEPT_BOTH, FEEDBACK]),
]


def main() -> None:
    client = get_client(SCRIPT)

    # Step 1: Collect the findings as in step 3 of the exercise. Conflicting ones are both kept: the research
    # subagents report what each study says and leave the comparison to synthesis.
    findings, rejected = research(client, BRIEFS)
    for fid, f in findings.items():
        print(f"[1] {fid} {', '.join(sorted(percentages(f['content']['evidence']))) or '-'}  {cite(f)}")
    for bad, reason in rejected:
        print(f"[1] rejected ({reason}): {bad['content']['claim']}")

    drafts = synthesise(client, QUESTION, findings, INSTRUCTIONS, STATUS_SCHEMA, report_problems)
    for n, (statements, problems) in enumerate(drafts, 1):
        print(f"[2] draft {n}: " + ", ".join(f"{s['status']} {'+'.join(s['finding_ids'])}" for s in statements))
        print("[3]   " + ("\n      ".join(problems) or "no finding or figure was dropped or made up"))
    statements, problems = drafts[-1]
    render(statements, findings)

    # The two studies that disagree, looked up by source because a live run may number its findings differently.
    pair = {i for i, f in findings.items() if f["metadata"]["source"] in (UP["metadata"]["source"], DOWN["metadata"]["source"])}
    contested = [s for s in statements if s["status"] == "contested" and len(pair) == 2 and pair <= set(s["finding_ids"])]
    check("the two studies that disagree share one contested statement", bool(contested))
    check("it gives both figures, 9% and 6%", any({"9%", "6%"} <= percentages(s["text"]) for s in contested))
    check("it says what may explain the difference", any(s["difference"] for s in contested))
    check("every finding is used, every figure is in a finding cited for it", bool(statements) and not citation_problems(statements, findings))
    check("established and contested findings are in separate sections", {"established", "contested"} <= {s["status"] for s in statements})
    check("the final draft passes every rule checked at [3]", not problems)


if __name__ == "__main__":
    main()
