"""
Writes a report where two credible sources disagree, keeping both.

  - The research marks the conflict; the synthesis must not pick a side.
  - Code checks the draft for signs of a silent choice.

Run:
  python -m synthesis.conflicts         scripted replies, no key needed
  python -m synthesis.conflicts --live  real Claude in every role
"""

from __future__ import annotations

from functools import partial

from coordinator.loop import AgentStopped, quiet
from findings.attribution import citation_problems, cite, percentages
from findings.collect import Research, collect
from findings.schema import STRING, listing, obj
from synthesis.drafts import synthesise
from synthesis.report import SECTIONS, render

# Step 2: Give every statement a status, so the report can distinguish well-established from contested findings.
#
#   Well established means two or more sources agree; contested means credible sources disagree. A report that lists every statement the same way hides this: fewer resignations, 28% in a trial and 25% in a survey, would look no surer than a figure that another study contradicts. For each statement, someone has to say whether its sources agree.
#
#   Good practice: add a required status field (established, contested, single source) to Claude's output schema, so it must judge whether its sources agree.
#   Bad practice: asking for a plain summary: nothing makes Claude say whether its sources agree, so a disputed figure can read as settled.
#
#   So every statement the synthesis subagent writes must carry a status, established, contested or single_source, and difference says what may explain a contested one; synthesise(client, question, findings, instructions, schema, find_problems) asks for STATUS_SCHEMA.
# Each statement has its text, a status, the ids of the findings it rests on, and difference.
STATUS_SCHEMA = obj(statements=listing(obj(
    text=STRING,
    # status may only be one of the keys of SECTIONS, the three sections of the report.
    status={"type": "string", "enum": list(SECTIONS)},
    finding_ids=listing(STRING),
    # difference explains a contested statement, such as who was measured and how. It is null for the others.
    difference={"type": ["string", "null"], "description": "Contested only: what may explain the difference"})))
# INSTRUCTIONS say what each status means, and that a contested statement gives every figure, chooses none and doesn't average.
INSTRUCTIONS = ("Combine these findings into one statement per topic, and give each a status. established: two or more "
                "sources point the same way. contested: sources point different ways; give every figure, choose none, "
                "don't average, and say in `difference` how the studies differ (who was measured, how, when). "
                "single_source: only one source. Use every finding. Repeat each percentage from the excerpts you cite. "
                "Leave addresses out: the ids carry them.")


def report_problems(statements: list[dict], findings: dict, conflicts: list[dict] = ()) -> list[str]:
    # Step 3: Verify the synthesis output preserves both values with source attribution rather than arbitrarily selecting one.
    #
    #   A silent choice is easy to miss: the scripted first draft calls "9% more tickets per hour" established, from F2 alone, and never uses F3, the study that found 6% fewer. An average of the two, a figure no source gave, would hide the conflict just as well.
    #
    #   Good practice: check Claude's synthesis in code for silent choices (a finding left uncited, a figure dropped, a number no source gave) and send it back with the problems.
    #   Bad practice: trusting a draft because it reads well: picking one study, or averaging two, gives a clean answer that hides the conflict.
    #
    #   So code checks every draft for the signs of such a choice, and a draft with problems goes back to synthesis once; report_problems(statements, findings, conflicts) lists them.
    # citation_problems(statements, findings) already catches a finding nobody cites, and a percentage that no cited excerpt has, such as an average.
    problems = citation_problems(statements, findings)
    # contested holds, for each contested statement, the set of sources its findings come from.
    contested = []
    for s in statements:
        if s["status"] == "contested":
            # Only ids that are in findings count; each one's source comes from its metadata.
            contested.append({findings[i]["metadata"]["source"] for i in s["finding_ids"] if i in findings})
    # Sources that a subagent marked as conflicting must share one contested statement. A conflict nobody marked is left to Claude's judgement.
    for c in conflicts:
        # set(c["sources"]) <= sources asks whether one contested statement holds every source of the conflict.
        if not any(set(c["sources"]) <= sources for sources in contested):
            problems.append(f"keep in one contested statement: {', '.join(c['sources'])}")
    # Then each statement on its own: cited is its findings, sources their addresses, known every percentage in their excerpts.
    for s in statements:
        cited = [findings[i] for i in s["finding_ids"] if i in findings]
        sources = {f["metadata"]["source"] for f in cited}
        known = percentages(" ".join(f["content"]["evidence"] for f in cited))
        # A percentage of a cited finding that the statement leaves out is a quiet choice too.
        if dropped := known - percentages(s["text"]):
            problems.append(f"percentage left out ({', '.join(sorted(dropped))}): {s['text']}")
        # established and contested need two sources or more, and single_source exactly one.
        if s["status"] != "single_source" and len(sources) < 2:
            problems.append(f"{s['status']} needs two sources: {s['text']}")
        if s["status"] == "single_source" and len(sources) > 1:
            problems.append(f"single_source, but it cites {len(sources)}: {s['text']}")
        # A contested statement must say what may explain the difference.
        if s["status"] == "contested" and not s["difference"]:
            problems.append(f"contested, but the difference is not explained: {s['text']}")
        # And difference may not bring in a percentage that its cited findings don't have.
        if stray := percentages(s["difference"] or "") - known:
            problems.append(f"{', '.join(sorted(stray))} in `difference` is not in the cited findings: {s['text']}")
    return problems


def combine(client, question: str, research: Research) -> list[tuple[list, list]]:
    """Have synthesis combine the findings. Returns every draft with its problems. What to do about a marked conflict
    is decided here, before synthesis: its brief names the sources, and they must end up in one contested statement."""
    marked = "".join(f"\nContested: {', '.join(c['sources'])}. {c['difference']}" for c in research.conflicts)
    return synthesise(client, question, research.findings, INSTRUCTIONS + marked, STATUS_SCHEMA,
                      partial(report_problems, conflicts=research.conflicts))


def research_report(client, question: str, briefs: list, log=quiet) -> tuple[list[dict], list[str], dict]:
    """From briefs to a checked report. Returns the statements, their open problems, and the findings behind them."""
    # Step 1: Test with conflicting source data: the research subagent reports both values and marks the conflict.
    #
    #   Here two credible sources with different statistics: one study found fully remote agents close 9% more tickets per hour, another 6% fewer. A subagent that kept only one would make the question look settled, and nobody later would know the other study existed.
    #
    #   Good practice: test research agents with sources that disagree, and tell them to report every value and mark the conflict, so the choice is made later, with all the evidence.
    #   Bad practice: testing only with sources that agree: you never see whether your agents keep a conflict or quietly pick one side.
    #
    #   So the brief tells the web-search subagent to return both studies and mark the conflict, picking no side, and combine() decides later what to do with it; research_report(client, question, briefs, log) starts the research.
    # collect(client, briefs) runs one research subagent per brief, checks each finding against its source, and keeps the conflicts they marked.
    research = collect(client, briefs)
    # Each kept finding is shown with its percentages and with cite(finding), its source and date.
    for fid, f in research.findings.items():
        log(f"[1] {fid} {', '.join(sorted(percentages(f['content']['evidence']))) or '-'}  {cite(f)}")
    # A finding whose excerpt or date did not match its source is shown with the reason.
    for bad, reason in research.rejected:
        log(f"[1] rejected ({reason}): {bad['content']['claim']}")
    # research.conflicts holds the sources a subagent marked as disagreeing; combine(client, question, research) passes them on.
    for c in research.conflicts:
        log("[1] marked as conflicting:\n      " + "\n      ".join(c["sources"]))
    # A research subagent that gave no findings is shown with its failure type.
    for e in research.failed:
        log(f"[1] no findings from {e['agent']}: {e['failure_type']}")

    drafts = combine(client, question, research)
    for n, (statements, problems) in enumerate(drafts, 1):
        log(f"[2] draft {n}: " + ", ".join(f"{s['status']} {'+'.join(s['finding_ids'])}" for s in statements))
        log("[3]   " + ("\n      ".join(problems) or "no finding or percentage was dropped or made up"))
    statements, problems = drafts[-1]
    log(f"[4] report{', NOT READY: it still breaks a rule, see [3]' if problems else ''}")
    log(render(statements, research.findings))
    return statements, problems, research.findings


def main() -> None:
    from claude_env import get_client
    from demo import conflict_replies as demo
    from demo.checks import check
    from explain import explained

    say = explained({
        1: "A subagent that finds a conflict reports both values and marks it. It doesn't choose, because it knows only its brief.",
        2: "Each statement needs a status, so Claude has to decide whether its sources agree.",
        3: "Code looks for the signs of a silent choice: a finding left out, a percentage lost, or an average no source gave.",
        4: "One section per status shows how firm each statement is. Contested figures stand side by side, each with its source.",
    })
    client = get_client(demo.SCRIPT)
    statements, problems, findings = research_report(client, demo.QUESTION, demo.BRIEFS, log=say)

    # The two studies that disagree, looked up by source:
    # a live run may number its findings differently.
    sources = {f["metadata"]["source"] for f in (demo.UP, demo.DOWN)}
    pair = {i for i, f in findings.items() if f["metadata"]["source"] in sources}
    contested = [s for s in statements
                 if s["status"] == "contested" and len(pair) == 2 and pair <= set(s["finding_ids"])]
    check("the two studies that disagree share one contested statement", bool(contested))
    check("it gives both figures, 9% and 6%", any({"9%", "6%"} <= percentages(s["text"]) for s in contested))
    check("it says what may explain the difference", any(s["difference"] for s in contested))
    check("every finding is used, every percentage is in a finding cited for it",
          bool(statements) and not citation_problems(statements, findings))
    check("established and contested findings are in separate sections",
          {"established", "contested"} <= {s["status"] for s in statements})
    check("the final draft passes every rule checked at [3]", not problems)


if __name__ == "__main__":
    try:
        main()
    except AgentStopped as exc:  # real Claude can refuse, or run out of tokens
        raise SystemExit(f"No answer: {exc}")
