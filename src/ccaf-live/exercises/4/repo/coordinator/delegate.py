"""
Runs a coordinator that delegates research to subagents.

  - The coordinator has only the Agent tool, and writes each brief.
  - Each brief must stand alone: it is the subagent's only message.
  - This file writes out what the Agent SDK does for you;
    the same team on the SDK is in coordinator/agent_sdk.py.

Run:
  python -m coordinator.delegate         scripted replies, no key needed
  python -m coordinator.delegate --live  real Claude in every role
"""

from __future__ import annotations

from coordinator.calls import run_call
from coordinator.loop import AgentStopped, quiet, talk, tool_result, wrap
from findings.attribution import percentages
from sources.library import BY_SOURCE
from sources.tools import TOOLS
from subagents.team import AGENTS, RESEARCHERS

# Step 1: Ensure the coordinator's allowedTools includes "Task", which is called Agent now, and nothing else.
#
#   The coordinator is the manager of the research team: it hands each part of the question to a teammate and does not search itself. If it had search_web as well as Agent, it could skip its team and answer "what does working from home change?" from one quick search of its own.
#
#   Good practice: give the coordinator only the Agent tool, so the only way it can answer is through its subagents.
#   Bad practice: in the Agent SDK, listing tools in allowed_tools and thinking that limits them: it only skips the permission prompt; the tools option decides what Claude has.
#
#   So the coordinator's list holds one name, Agent, the tool that starts a subagent and was once called Task, and coordinate(client, question, run_calls) sends Claude only the tools on that list; coordinator/agent_sdk.py does the same with tools= and allowed_tools=.
# ALLOWED_TOOLS is the coordinator's whole tool list. ALL_TOOLS below turns the name Agent into AGENT_TOOL, the tool's definition for the API.
ALLOWED_TOOLS = ["Agent"]

# The prompt states the goal and what a good answer needs, not fixed steps,
# so Claude can choose which subagents a question needs.
# The other programs with a coordinator start from the same ROLE.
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
            # Step 2: Build a coordinator agent that delegates: run the subagent and the brief that Claude chose.
            #
            #   Delegating means the coordinator decides who does what. In the scripted run, for the question about resignations and new starters, Claude asks web-search for studies on resignations and document-analyst for the staff survey and the mentoring review, each with a brief, the text that says what to do.
            #
            #   Good practice: let Claude pick the subagent and write each brief, and describe every subagent clearly in the Agent tool, because Claude chooses from those descriptions.
            #   Bad practice: fixing in code which subagent runs, or vague descriptions such as "helper": the coordinator can't fit the team to the question, or sends work to the wrong one.
            #
            #   Choosing the subagent and writing its brief is Claude's part, so this code only reads them from each Agent call and runs it, or sends it back as in Step 4, in run_calls(calls) inside run_team(client, question, log).
            # Every Agent call names its subagent in subagent_type and holds its brief in prompt, as the input_schema of AGENT_TOOL requires.
            name, brief = call.input["subagent_type"], call.input["prompt"]
            # The log line shows who got which task, in the three-to-five-word description that Claude wrote for it.
            log(f"[2] coordinator -> {name}: {call.input['description']}")

            # Step 4: Make sure each subagent receives its research findings directly in its prompt: check the synthesis brief.
            #
            #   Synthesis combines what the other subagents found, but it sees nothing except its own brief. In the scripted run the coordinator first writes "Combine the findings above into a short answer.", and "above" is a conversation the synthesis subagent never sees, so it would not know a single source or percentage.
            #
            #   Good practice: put every finding a subagent needs, with its source and date, in its prompt, because a subagent sees only the prompt it is given.
            #   Bad practice: a brief such as "Combine the findings above" (the scripted first try): "above" is a conversation synthesis never sees, so it has no source or number.
            #
            #   So before synthesis runs, code compares its brief with the research reports so far, and refuses the call when a source or percentage is missing; missing_from(brief, reports) finds them.
            # reports holds the final text of every research subagent that has run, web-search and document-analyst.
            reports = [e["report"] for e in record if e["agent"] in RESEARCHERS and e["ran"]]
            # missing_from(brief, reports) lists the source names and percentages that the reports have and the brief leaves out. Only a synthesis brief is checked.
            lost = missing_from(brief, reports) if name == "synthesis" else []
            # A synthesis brief that loses one of them, or that comes before any research, is not run.
            # In the Agent SDK, a PreToolUse hook on the Agent tool could make the same check.
            if name == "synthesis" and (lost or not reports):
                log(f"[4]   refused, the brief was: \"{brief[:60]}\"")
                log(f"      sources and percentages left out: {len(lost)}")
                # The refused call goes into the record with ran set to False, so the checks at the end can tell it apart.
                record.append({"agent": name, "brief": brief, "report": "", "ran": False})
                # tool_result(call, reason, failed=True) sends the coordinator an error that names what is missing, so it can write the brief again.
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

    # Step 5: Check that it delegates to at least two subagents, and look in the synthesis brief, not only in the answer.
    #
    #   An answer can read well and still have lost something on the way: if the 25% from the staff survey was not in the synthesis brief, synthesis could only leave it out or guess. The answer rests on that brief, so the brief is where to look.
    #
    #   Good practice: when you test a team of agents, check what each subagent was given, not only the final answer; a fluent answer can hide a finding lost on the way.
    #   Bad practice: judging the run by the final answer alone: it reads just as well when a source was dropped between subagents, so the loss goes unseen.
    #
    #   So the program keeps the calls that really ran, sorts their briefs and reports by subagent, and the PASS lines test them with missing_from(briefs[-1], reports).
    # record from run_team(client, question, log) has every Agent call; ran keeps the ones that ran, without the refused brief.
    ran = [e for e in record if e["ran"]]
    # reports holds what the research subagents found, and briefs what synthesis was given, the last one last.
    reports = [e["report"] for e in ran if e["agent"] in RESEARCHERS]
    briefs = [e["brief"] for e in ran if e["agent"] == "synthesis"]
    # The answer is printed in short lines by wrap(answer, 6), so it fits the terminal on the web page.
    say("[5] answer:")
    print(wrap(answer, 6))

    check("the coordinator's allowed tools include Agent (once called Task)", "Agent" in ALLOWED_TOOLS)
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
