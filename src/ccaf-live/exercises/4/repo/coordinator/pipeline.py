"""
The whole research pipeline in one run. Its parts are the exam pages:

  E4.1  a coordinator delegates, briefs stand alone     delegate.py
  E4.2  the calls of one response run together          parallel.py
  E4.3  every finding is checked and keeps its source   findings/
  E4.4  a failure costs one part, the gap is named      errors/
  E4.5  sources that disagree are both kept             synthesis/

  python -m coordinator.pipeline         scripted replies, no key needed
  python -m coordinator.pipeline --live  real Claude in every role; the
                                         slow search is simulated
"""

from __future__ import annotations

import json

from coordinator.calls import run_call
from coordinator.delegate import coordinate
from coordinator.loop import AgentStopped, json_format, quiet, read_json
from coordinator.parallel import run_together
from errors.coverage import GAPS, TEAM, render_gaps, unnamed_gaps, update_failed
from errors.deadline import with_deadline
from findings.collect import Research, ask_for_findings
from findings.schema import obj
from synthesis.conflicts import combine, report_problems
from synthesis.report import render

PROMPT = TEAM + (" When the research is back, call synthesis. Code adds the checked findings to your brief, partial "
                 "results included, so write only what to do about conflicts and gaps. Its statements go into the "
                 "report as they are. Then reply with coverage_gaps.")


def already_read(error: dict) -> dict:
    """What a failed subagent had read before it stopped, as findings. It wrote no claims, so each passage speaks for
    itself."""
    return {"findings": [{"content": {"claim": page["text"], "evidence": page["text"]},
                          "metadata": {"source": page["source"], "published": page["published"]}}
                         for page in error["partial_results"]], "conflicts": []}


def run_pipeline(client, question: str, took, log=quiet) -> tuple[str, list[str]]:
    """From a question to a report. Returns the report, and what is still wrong with it."""
    research, failed, statements = Research(), set(), []

    def write_statements(client, name: str, brief: str) -> dict:
        """The synthesis call. The coordinator's brief says what to do; code adds the findings, so none is forgotten."""
        nonlocal statements
        if not research.findings:
            raise AgentStopped("no findings yet, do the research first", "no_research")
        statements, problems = combine(client, f"{question}\n{brief}", research)[-1]
        return {"statements": statements, "problems": problems}

    def run_one(call) -> dict:
        if call.input["subagent_type"] == "synthesis":
            return run_call(client, call, run=write_statements)
        partial: list[dict] = []
        return run_call(client, call, partial, run=ask_for_findings, run_tool=with_deadline(partial, took))

    def run_calls(calls: list) -> list[dict]:
        log(f"coordinator: {len(calls)} call(s) in one response")
        results = run_together(calls, run_one)
        update_failed(failed, calls, results)
        for call, result in zip(calls, results):
            output = json.loads(result["content"])
            log(f"  {call.input['subagent_type']}: {call.input['description']}")
            if result["is_error"]:
                research.add(already_read(output))
                log(f"    {output['failure_type']}: \"{output['attempted_query'][:60]}\"")
                for page in output["partial_results"]:
                    log(f"    kept, read before that: {page['source']}")
            elif call.input["subagent_type"] == "synthesis":
                log(f"    statements: {len(output['statements'])}, problems: {len(output['problems'])}")
            else:
                rejected = research.add(output)
                log(f"    findings: {len(output['findings'])}, rejected: {len(rejected)}, "
                    f"conflicts marked: {len(output['conflicts'])}")
                if rejected:  # tell the coordinator, or it takes the topic for covered
                    result["content"] = json.dumps({**output, "rejected": rejected})
        return results

    output = coordinate(client, question, run_calls, prompt=PROMPT, output_config=json_format(obj(coverage_gaps=GAPS)))
    gaps = read_json(output)["coverage_gaps"]

    # Check once more at the end: a finding that came in after the synthesis is in no statement.
    problems = report_problems(statements, research.findings, research.conflicts) if statements else ["no synthesis"]
    problems += [f"{name} failed, and no gap names it" for name in unnamed_gaps(failed, gaps)]
    return render(statements, research.findings) + "\n" + render_gaps(gaps), problems


def main() -> None:
    from claude_env import get_client
    from demo import pipeline_replies as demo

    report, problems = run_pipeline(get_client(demo.SCRIPT), demo.QUESTION, demo.slow_search, log=print)
    print(f"report\n{report}")
    if problems:
        print("NOT READY\n  " + "\n  ".join(problems))
    else:
        print("READY: every finding is used, every percentage is in its source, every failure is named")


if __name__ == "__main__":
    try:
        main()
    except AgentStopped as exc:  # real Claude can refuse, or run out of tokens
        raise SystemExit(f"No answer: {exc}")
