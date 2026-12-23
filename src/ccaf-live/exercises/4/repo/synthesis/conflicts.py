"""
E4.5 · Two credible sources disagree, and the report keeps both
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - When credible sources give different numbers, the report shows both,
    each with its source and date.
  - It says what may explain the difference: another date, another group
    of people, another way of measuring.
  - Separate sections show which findings are well established and which
    are contested.
  - The subagent that finds a conflict finishes its work, reports both
    values and marks the conflict. The coordinator decides what to do
    before synthesis.
  - Every finding carries its date. Two figures from different years can
    both be right: a change over time is not a contradiction.

KEY IDEAS
  - Every statement must carry a status, so Claude has to decide whether
    the sources agree. Code then checks that no percentage was dropped
    or made up.
  - Distractor: "use the newer study". Wrong: the date is a fact to
    report with the figure. It doesn't make the older study false.
  - Distractor: "take the average of the two". Wrong: no source measured
    that number, and nobody can check it.
  - Distractor: "keep the source with the better reputation". Wrong:
    both are credible, and the reader can't tell that a choice was made.

RUN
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

# Step 2: Every statement needs a status, so Claude has to decide whether the sources agree. `difference` is
# where a contested statement explains itself; it is null for the others.
STATUS_SCHEMA = obj(statements=listing(obj(
    text=STRING,
    status={"type": "string", "enum": list(SECTIONS)},
    finding_ids=listing(STRING),
    difference={"type": ["string", "null"], "description": "Contested only: what may explain the difference"})))
INSTRUCTIONS = ("Combine these findings into one statement per topic, and give each a status. established: two or more "
                "sources point the same way. contested: sources point different ways; give every figure, choose none, "
                "don't average, and say in `difference` how the studies differ (who was measured, how, when). "
                "single_source: only one source. Use every finding. Repeat each percentage from the excerpts you cite. "
                "Leave addresses out: the ids carry them.")


def report_problems(statements: list[dict], findings: dict, conflicts: list[dict] = ()) -> list[str]:
    # Step 3: The rules that code can check. A finding nobody cites, or a percentage missing from the text, is how a
    # quiet choice between two sources shows up; a percentage from no source is an average. Two sources a subagent
    # marked as conflicting must share one contested statement. A conflict nobody marked is Claude's judgement.
    problems = citation_problems(statements, findings)
    contested = [{findings[i]["metadata"]["source"] for i in s["finding_ids"] if i in findings}
                 for s in statements if s["status"] == "contested"]
    problems += [f"keep in one contested statement: {', '.join(c['sources'])}"
                 for c in conflicts if not any(set(c["sources"]) <= sources for sources in contested)]
    for s in statements:
        cited = [findings[i] for i in s["finding_ids"] if i in findings]
        sources = {f["metadata"]["source"] for f in cited}
        known = percentages(" ".join(f["content"]["evidence"] for f in cited))
        if dropped := known - percentages(s["text"]):
            problems.append(f"percentage left out ({', '.join(sorted(dropped))}): {s['text']}")
        if s["status"] != "single_source" and len(sources) < 2:
            problems.append(f"{s['status']} needs two sources: {s['text']}")
        if s["status"] == "single_source" and len(sources) > 1:
            problems.append(f"single_source, but it cites {len(sources)}: {s['text']}")
        if s["status"] == "contested" and not s["difference"]:
            problems.append(f"contested, but the difference is not explained: {s['text']}")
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
    # Step 1: A research subagent that reads two studies that disagree reports both and marks the conflict. It
    # picks no side: it knows only its own brief. What to do is decided before synthesis, in combine().
    research = collect(client, briefs)
    for fid, f in research.findings.items():
        log(f"[1] {fid} {', '.join(sorted(percentages(f['content']['evidence']))) or '-'}  {cite(f)}")
    for bad, reason in research.rejected:
        log(f"[1] rejected ({reason}): {bad['content']['claim']}")
    for c in research.conflicts:
        log("[1] marked as conflicting:\n      " + "\n      ".join(c["sources"]))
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

    # The two studies that disagree, looked up by source: a live run may number its findings differently.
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
