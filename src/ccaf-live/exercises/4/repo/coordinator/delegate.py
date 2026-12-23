"""
E4.1 · A coordinator that delegates, and briefs that stand alone
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - The coordinator starts subagents through one tool. The exam calls it
    Task and wants "Task" in allowedTools. Today it is called Agent
    ("Task" still works as an alias), and allowed_tools only means
    "don't ask for permission".
  - A subagent starts without the coordinator's conversation. It gets
    its own system prompt, its tools and the prompt it is given. (Claude
    Code and the Agent SDK can also load CLAUDE.md. The findings are not
    in there.)
  - So the synthesis subagent knows the findings only if the coordinator
    writes them, complete, into its prompt.
  - All communication goes through the coordinator. The subagents never
    talk to each other here.
  - The coordinator's prompt states the goal and what a good answer
    needs, not a fixed list of steps. So it can pick only the subagents
    a question needs.

KEY IDEAS
  - Each subagent has one job and only the tools that job needs. The
    synthesis subagent has none, so it can't fill a gap by searching on
    its own.
  - Distractor: "synthesis runs last, so it can see the earlier
    reports". Wrong: the order changes nothing. A fresh context has no
    "findings above".
  - Distractor: "defining the subagents is enough". Wrong: the
    coordinator also needs the tool that starts them, so the exam wants
    Task in its allowedTools. (Today Agent is a default tool and
    starting a subagent asks no permission. It is missing only when
    tools= or a deny rule leaves it out; agent_sdk.py lists it in
    tools=.)
  - Distractor: "a subagent that is called again still knows its first
    task". Wrong: every new call starts with an empty conversation.

RUN
  python -m coordinator.delegate         scripted replies, no key needed
  python -m coordinator.delegate --live  real Claude in every role

This file writes out what the Agent SDK does for you. The same team on
the SDK is in coordinator/agent_sdk.py.
"""

from __future__ import annotations

from coordinator.calls import run_call
from coordinator.loop import AgentStopped, quiet, talk, tool_result, wrap
from findings.attribution import percentages
from sources.library import BY_SOURCE
from sources.tools import TOOLS
from subagents.team import AGENTS, RESEARCHERS

# Step 1: The coordinator is allowed one tool: Agent. Without it there is no way to delegate. With search_web
# in this list it could skip the team and do the research itself.
ALLOWED_TOOLS = ["Agent"]

# The prompt states the goal and what a good answer needs, not a fixed list of steps, so Claude can choose which
# subagents a question needs. The other pages with a coordinator start from the same ROLE.
ROLE = ("You coordinate a research team. Goal: an answer that covers every part of the question and gives a source and "
        "date for each claim. Split the question into parts that don't overlap, choose only the subagents it needs, and "
        "put into each brief everything that subagent has to know.")
PROMPT = ROLE + (" Findings from more than one subagent go to synthesis. If a part of the question is still open after "
                 "that, delegate again with a narrower brief. Then reply with the answer.")
AGENT_TOOL = {
    "name": "Agent", "strict": True,
    "description": "Start a subagent. It cannot see this conversation or other subagents' reports: everything it "
                   "needs must be in prompt. Only its final report comes back.\n"
                   + "\n".join(f"- {name}: {agent['description']}" for name, agent in AGENTS.items()),
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["subagent_type", "description", "prompt"],
        "properties": {
            "subagent_type": {"type": "string", "enum": list(AGENTS)},
            "description": {"type": "string", "description": "The task in three to five words"},
            "prompt": {"type": "string", "description": "The full brief, including any findings to work from"}}},
}
ALL_TOOLS = {"Agent": AGENT_TOOL, **TOOLS}


def coordinate(client, question: str, run_calls, prompt: str = PROMPT, **extra) -> str:
    """The coordinator's own conversation. Every page that has a coordinator starts it here."""
    return talk(client, prompt, [ALL_TOOLS[name] for name in ALLOWED_TOOLS], question, run_calls, **extra)


def missing_from(brief: str, reports: list[str]) -> list[str]:
    """What the research reports say and the brief leaves out: their sources, and their percentages. A finding without
    a number still needs a reader."""
    said = " ".join(reports)
    return [s for s in BY_SOURCE if s in said and s not in brief] + sorted(percentages(said) - percentages(brief))


def run_team(client, question: str, log=quiet) -> tuple[str, list[dict]]:
    """Let the coordinator work with the whole team. Returns its answer and a record of every Agent call."""
    record: list[dict] = []

    def run_calls(calls: list) -> list[dict]:
        results = []
        for call in calls:
            # Step 2: Claude chose the subagent and wrote its brief. This code only carries the call out.
            name, brief = call.input["subagent_type"], call.input["prompt"]
            log(f"[2] coordinator -> {name}: {call.input['description']}")

            # Step 4: Check the synthesis brief before running it. If it leaves out a source or a percentage, the
            # subagent can't know it, so refuse and say why. In the Agent SDK a PreToolUse hook on Agent can do this.
            reports = [e["report"] for e in record if e["agent"] in RESEARCHERS and e["ran"]]
            lost = missing_from(brief, reports) if name == "synthesis" else []
            if name == "synthesis" and (lost or not reports):
                log(f"[4]   refused, the brief was: \"{brief[:60]}\"")
                log(f"      sources and percentages left out: {len(lost)}")
                record.append({"agent": name, "brief": brief, "report": "", "ran": False})
                reason = ("Not run. The subagent sees only your prompt. Put every finding in it, with source and date. "
                          f"Missing: {', '.join(lost) or 'all research'}")
                results.append(tool_result(call, reason, failed=True))
                continue

            result = run_call(client, call)
            report = result["content"]
            log(f"[3]   fresh context: 1 message, {len(brief)} characters")
            log(f"      report back: {len(report)} characters")
            record.append({"agent": name, "brief": brief, "report": report, "ran": not result["is_error"],
                           "known": reports})
            results.append(result)
        return results

    return coordinate(client, question, run_calls), record


def main() -> None:
    from claude_env import get_client
    from demo import delegate_replies
    from demo.checks import check
    from explain import explained

    say = explained({
        1: "Agent is the tool that starts subagents. With a search tool as well, the coordinator could skip its team.",
        2: "Claude picks the subagent and writes its brief, the text that says what to do. Code runs it, or sends it back.",
        3: "The brief is the subagent's only message. The coordinator's conversation stays behind; only a final report returns.",
        4: "Synthesis can't know what its brief leaves out. So code refuses to run it and tells the coordinator what is missing.",
        5: "The answer rests on the synthesis brief. So the checks below look in that brief for every source and percentage.",
    })
    say(f"[1] coordinator's allowed tools: {', '.join(ALLOWED_TOOLS)}")
    for name, agent in AGENTS.items():
        print(f"      {name}: {', '.join(agent['tools']) or 'no tools'}")

    answer, record = run_team(get_client(delegate_replies.SCRIPT), delegate_replies.QUESTION, log=say)

    # Step 5: The answer rests on what was in the synthesis brief, so check that brief, not only the answer.
    ran = [e for e in record if e["ran"]]
    reports = [e["report"] for e in ran if e["agent"] in RESEARCHERS]
    briefs = [e["brief"] for e in ran if e["agent"] == "synthesis"]
    say("[5] answer:")
    print(wrap(answer, 6))

    check("the coordinator's allowed tools include Agent (exam: Task)", "Agent" in ALLOWED_TOOLS)
    check("it delegated to at least two research subagents",
          len({e["agent"] for e in ran} & set(RESEARCHERS)) >= 2)
    check("the synthesis brief contains every source and percentage found",
          bool(briefs) and not missing_from(briefs[-1], reports))
    check("no synthesis ran on a brief without the findings known by then", bool(briefs) and all(
        e["known"] and not missing_from(e["brief"], e["known"]) for e in ran if e["agent"] == "synthesis"))


if __name__ == "__main__":
    try:
        main()
    except AgentStopped as exc:  # real Claude can refuse, or run out of tokens
        raise SystemExit(f"No answer: {exc}")
