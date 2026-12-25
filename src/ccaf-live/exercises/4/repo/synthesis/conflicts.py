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

# One statement of a draft: its text, status, finding_ids and difference.
Statement = dict

# A draft: its statements, in the order synthesis wrote them.
Statements = list[Statement]

# What research_report() gives back: the statements, their open problems, and the findings by id.
CheckedReport = tuple[Statements, list[str], dict]

#   Good practice: add a required status field (established, contested, single source) to the model's output schema, so it must judge whether its sources agree.

#   Bad practice: asking for a plain summary: nothing makes the model say whether its sources agree, so a disputed figure can read as settled.

# Step 2:

# STATUS_SCHEMA: each statement has its text, a status that must be a key of SECTIONS (enum: the three sections), its finding_ids, and a difference that explains a contested one (null for others).
STATUS_SCHEMA = obj(statements=listing(obj(
    text=STRING,
    status={"type": "string", "enum": list(SECTIONS)},
    finding_ids=listing(STRING),
    difference={"type": ["string", "null"], "description": "Contested only: what may explain the difference"})))

# INSTRUCTIONS say what each status means, and that a contested statement gives every figure, chooses none and doesn't average.
INSTRUCTIONS = ("Combine these findings into one statement per topic, and give each a status. established: two or more "
                "sources point the same way. contested: sources point different ways; give every figure, choose none, "
                "don't average, and say in `difference` how the studies differ (who was measured, how, when). "
                "single_source: only one source. Use every finding. Repeat each percentage from the excerpts you cite. "
                "Leave addresses out: the ids carry them.")


#   Good practice: check the model's synthesis in code for silent choices (a finding left uncited, a figure dropped, a number no source gave) and send it back with the problems.

#   Bad practice: trusting a draft because it reads well: picking one study, or averaging two, gives a clean answer that hides the conflict.

# report_problems(): checks a synthesis draft for signs of a silent choice, on top of citation_problems().
#   def report_problems(...)  makes a function with this name; combine()
#                             below hands it to synthesise(), and
#                             coordinator/pipeline.py calls it
#   statements: Statements    input: the draft's statements,
#                             [RESIGN, KEPT_BOTH, FEEDBACK]
#   findings: dict            input: the findings by id, "F1" to "F5"
#   conflicts: list[dict]     input: the sources a subagent marked as
#                             disagreeing, [{"sources": [...], ...}]
#   = ()                      when it is left out: no marked conflicts
#   -> list[str]              returns every problem as a text: "F3 is
#                             not used in any statement"; [] if none
def report_problems(statements: Statements, findings: dict, conflicts: list[dict] = ()) -> list[str]:
    # Step 3:

    # citation_problems() first finds statements without a source, ids that don't exist, stray percentages and unused findings.
    problems = citation_problems(statements, findings)

    # contested will hold, for each contested statement, the set of sources its findings come from.
    contested = []

    # We go through the statements and look only at the contested ones.
    for s in statements:
        # If the statement is contested, we gather the sources of its findings.
        if s["status"] == "contested":
            # We start an empty set (set()) for this statement's sources: each address is kept once.
            statement_sources = set()

            # We go through the statement's finding ids, "F2" and "F3".
            for i in s["finding_ids"]:
                # If the id is in findings, we add that finding's source, from its metadata; an id that doesn't exist is left out.
                if i in findings:
                    statement_sources.add(findings[i]["metadata"]["source"])

            # We add this statement's set of sources to contested.
            contested.append(statement_sources)

    # Sources that a subagent marked as conflicting must share one contested statement; a conflict nobody marked is left to the model's judgement.
    for c in conflicts:
        # If no contested statement holds every source of the conflict, we add a problem that names the sources.
        #   set(c["sources"])         the conflict's two addresses, as a set
        #   <= sources                True when all of them are in sources
        #   for sources in contested  tried with each contested statement
        #   not any(...)              True when none of them holds them all
        if not any(set(c["sources"]) <= sources for sources in contested):
            problems.append(f"keep in one contested statement: {', '.join(c['sources'])}")

    # Then we check each statement on its own.
    for s in statements:
        # cited will hold the statement's findings that really exist.
        cited = []

        # We go through the statement's finding ids.
        for i in s["finding_ids"]:
            # If the id is in findings, we add its finding to cited; an id that doesn't exist is left out.
            if i in findings:
                cited.append(findings[i])

        # sources is the set of their addresses, from each finding's metadata (the braces are a short for loop that makes a set).
        #   f["metadata"]["source"]  a finding's address
        #   for f in cited           taken from each cited finding
        #   {...}                    a set: an address counts once
        sources = {f["metadata"]["source"] for f in cited}

        # known is every percentage in their excerpts, joined into one text first.
        #   f[...]["evidence"] for f in cited  each cited excerpt
        #   " ".join(...)                      all of them in one text
        #   percentages(...)                   its percentages: {"9%"}
        known = percentages(" ".join(f["content"]["evidence"] for f in cited))

        # dropped is each percentage of the cited findings that the statement's text leaves out (`-` between two sets keeps what is only in the first).
        dropped = known - percentages(s["text"])

        # The mistake this catches: a percentage left out is a quiet choice too. If dropped has any, we name them in a problem.
        if dropped:
            # sorted() puts the dropped percentages in order, as a list: ["6%"].
            dropped_in_order = sorted(dropped)

            # ", ".join() makes one text of them: "6%".
            dropped_as_text = ", ".join(dropped_in_order)

            # We add a problem that names them and quotes the statement.
            problems.append(f"percentage left out ({dropped_as_text}): {s['text']}")

        # established and contested need two sources or more.
        if s["status"] != "single_source" and len(sources) < 2:
            problems.append(f"{s['status']} needs two sources: {s['text']}")

        # single_source needs exactly one.
        if s["status"] == "single_source" and len(sources) > 1:
            problems.append(f"single_source, but it cites {len(sources)}: {s['text']}")

        # A contested statement must say what may explain the difference.
        if s["status"] == "contested" and not s["difference"]:
            problems.append(f"contested, but the difference is not explained: {s['text']}")

        # stray is each percentage in the difference that its cited findings don't have (`or ""` gives an empty text for a difference that is null).
        stray = percentages(s["difference"] or "") - known

        # The difference may explain the figures, not bring in new ones: if stray has any, we name them in a problem.
        if stray:
            # sorted() puts the stray percentages in order, as a list.
            stray_in_order = sorted(stray)

            # ", ".join() makes one text of them.
            stray_as_text = ", ".join(stray_in_order)

            # We add a problem that names them and quotes the statement.
            problems.append(f"{stray_as_text} in `difference` is not in the cited findings: {s['text']}")

    # We return every problem found, an empty list for a clean draft.
    return problems


def combine(client, question: str, research: Research) -> list[tuple[list, list]]:
    """Have synthesis combine the findings. Returns every draft with its problems. What to do about a marked conflict
    is decided here, before synthesis: its brief names the sources, and they must end up in one contested statement."""
    marked = "".join(f"\nContested: {', '.join(c['sources'])}. {c['difference']}" for c in research.conflicts)
    return synthesise(client, question, research.findings, INSTRUCTIONS + marked, STATUS_SCHEMA,
                      partial(report_problems, conflicts=research.conflicts))


#   Good practice: test research agents with sources that disagree, and tell them to report every value and mark the conflict, so the choice is made later, with all the evidence.

#   Bad practice: testing only with sources that agree: you never see whether your agents keep a conflict or quietly pick one side.

# research_report(): goes from briefs to a checked report.
#   def research_report(...)  makes a function with this name; main()
#                             below and tests/test_conflicts.py run it
#   client                    the connection to the model
#   question: str             input: what to research, "What does
#                             working from home change: ..."
#   briefs: list              input: (subagent, brief) pairs,
#                             ("web-search", "Two topics, ...")
#   log=quiet                 where the log goes; quiet writes it nowhere
#   -> CheckedReport          returns the statements, their open
#                             problems ([] when none), and the findings
def research_report(client, question: str, briefs: list, log=quiet) -> CheckedReport:
    # Step 1:

    # collect(client, briefs) runs one research subagent per brief and checks each finding against its source; it returns a Research.
    research = collect(client, briefs)

    # We go through the kept findings by id, as (id, finding) pairs from items(): "F2" and its finding.
    for fid, f in research.findings.items():
        # percentages() finds the percentages in the finding's excerpt, as a set: {"9%"}.
        figures = percentages(f["content"]["evidence"])

        # sorted() puts them in order, as a list.
        figures_in_order = sorted(figures)

        # ", ".join() makes one text of them: "9%".
        figures_as_text = ", ".join(figures_in_order)

        # If the finding has no percentage, the text is empty, so we show "-" instead.
        if not figures_as_text:
            figures_as_text = "-"

        # We log the id, the figures and cite(f), the finding's source and date: "[1] F2 9%  https://example.com/reports/remote-output, 2024-11-18".
        log(f"[1] {fid} {figures_as_text}  {cite(f)}")

    # A finding whose excerpt or date did not match its source is shown with the reason.
    for bad, reason in research.rejected:
        log(f"[1] rejected ({reason}): {bad['content']['claim']}")

    # research.conflicts holds the sources a subagent marked as disagreeing, each shown on its own line; combine(client, question, research) passes them on.
    for c in research.conflicts:
        log("[1] marked as conflicting:\n      " + "\n      ".join(c["sources"]))

    # A research subagent that gave no findings is shown with its failure type.
    for e in research.failed:
        log(f"[1] no findings from {e['agent']}: {e['failure_type']}")

    # combine() has synthesis write the statements with their status, and returns every draft with its problems.
    drafts = combine(client, question, research)

    # We go through the drafts, numbered from 1 by enumerate(drafts, 1).
    for n, (statements, problems) in enumerate(drafts, 1):
        # statement_texts will hold one short text per statement of the draft.
        statement_texts = []

        # We go through the draft's statements.
        for statement in statements:
            # "+".join() joins the statement's finding ids: "F2+F3".
            ids_text = "+".join(statement["finding_ids"])

            # We add its status and its ids: "contested F2+F3".
            statement_texts.append(f"{statement['status']} {ids_text}")

        # We log the draft's number and its statements, joined with ", ": "[2] draft 2: established F1+F4, contested F2+F3, ...".
        log(f"[2] draft {n}: " + ", ".join(statement_texts))

        # Then its problems, one per line, or a line that says nothing was dropped or made up (the `or` gives the second text when there are none).
        #   "...".join(problems)  the problems, one under another
        #   or "no finding ..."   the text when there are none
        log("[3]   " + ("\n      ".join(problems) or "no finding or percentage was dropped or made up"))

    # The last draft, drafts[-1], is the one we report; its statements and its problems fill two names.
    statements, problems = drafts[-1]

    # If the last draft still has problems, the heading says NOT READY.
    if problems:
        warning = ", NOT READY: it still breaks a rule, see [3]"
    else:
        # If not, the heading has nothing after "report".
        warning = ""

    # We log the heading: "[4] report", with the warning after it when there is one.
    log(f"[4] report{warning}")

    # render() lays the report out in one section per status, with each finding's figures and source.
    log(render(statements, research.findings))

    # We return the statements, their open problems, and the findings behind them.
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
