"""
E4.1 · A coordinator that delegates, and briefs that stand alone
Exercise 4 · Design and Debug a Multi-Agent Research Pipeline

WHAT THE EXAM TESTS
  - The coordinator delegates through one tool. The exam calls it Task and wants "Task" in allowedTools.
    It is now called Agent ("Task" still works as an alias), and allowed_tools now only means "don't ask for
    permission": other tools stay available unless you take them away.
  - A subagent starts without the coordinator's conversation. It gets its own system prompt, its tools and the
    prompt it is given. (Claude Code and the Agent SDK can also load CLAUDE.md. The findings are not in there.)
  - So the synthesis subagent only knows the findings if the coordinator writes them into its prompt.

EXAM TRAP
  "Combine the findings above." There is no "above" in a fresh context. The subagent then says it has nothing,
  or makes something up.

RUN
  python step1_coordinator.py          scripted replies, no key needed
  python step1_coordinator.py --live   real Claude as coordinator and as every subagent

This file writes out what the Agent SDK does for you. step1_agent_sdk.py is the same team in the Agent SDK.
"""

from __future__ import annotations

import json
import textwrap

import sources
from claude_env import MODEL, get_client, reply, text, tool_use

QUESTION = "Does working from home change how often staff resign, and how well new starters are mentored?"
MAX_ROUNDS = 12  # safety net only

# Each subagent has its own job, its own instructions and only the tools that job needs.
AGENTS = {
    "web-search": {
        "description": "Finds published studies on the web.", "tools": ["search_web"],
        "prompt": "You research web pages. Run one search per topic in your brief. Report each finding in one line, "
                  "with its source address and publication date. Report only what the pages say."},
    "document-analyst": {
        "description": "Reads internal documents: " + ", ".join(d["source"] for d in sources.DOCUMENTS) + ".",
        "tools": ["read_document"],
        "prompt": "You read internal documents. Report each finding in one line, with its file name and publication "
                  "date. Report only what the documents say."},
    "synthesis": {
        "description": "Combines findings into one answer. Has no tools: it works only from the findings in its prompt.",
        "tools": [],
        "prompt": "You combine research findings into a short answer. Use only the findings in the message and keep the "
                  "source and date of each one."},
}
RESEARCHERS = ("web-search", "document-analyst")

# Step 1: The coordinator is allowed one tool: Agent. Without it there is no way to delegate. With search_web
# in this list it could skip the team and do the research itself.
COORDINATOR = {
    "allowed_tools": ["Agent"],
    "prompt": "You coordinate a research team. Send web research to web-search and internal files to document-analyst. "
              "When their reports are back, have synthesis combine them, then reply with its answer.",
}
AGENT_TOOL = {
    "name": "Agent", "strict": True,
    "description": "Start a subagent. It cannot see this conversation or other subagents' reports: everything it needs "
                   "must be in prompt. Only its final report comes back.\n"
                   + "\n".join(f"- {name}: {a['description']}" for name, a in AGENTS.items()),
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["subagent_type", "description", "prompt"],
        "properties": {"subagent_type": {"type": "string", "enum": list(AGENTS)},
                       "description": {"type": "string", "description": "The task in three to five words"},
                       "prompt": {"type": "string", "description": "The full brief, including any findings to work from"}}},
}
ALL_TOOLS = {"Agent": AGENT_TOOL, **sources.TOOLS}


def last_text(response) -> str:
    return next((b.text for b in reversed(response.content) if b.type == "text"), "")


def json_format(schema: dict) -> dict:
    """The output_config that makes Claude's final reply match a schema (used from step 3 on)."""
    return {"format": {"type": "json_schema", "schema": schema}}


def tool_result(call, content, failed: bool = False) -> dict:
    body = content if isinstance(content, str) else json.dumps(content)
    return {"type": "tool_result", "tool_use_id": call.id, "content": body, "is_error": failed}


def talk(client, agent: dict, tool_names: list[str], prompt: str, run_calls, **extra) -> str:
    """One agent's loop, the same for the coordinator and the subagents. Returns its final text."""
    messages = [{"role": "user", "content": prompt}]
    if tool_names:
        extra["tools"] = [ALL_TOOLS[name] for name in tool_names]
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=agent["prompt"], messages=messages, **extra)
        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": run_calls([b for b in response.content if b.type == "tool_use"])})
        elif response.stop_reason == "end_turn":
            return last_text(response)
        elif response.stop_reason != "schema_enforcement_failed":  # that one: discard the reply and ask again
            raise RuntimeError(f"stopped early: {response.stop_reason}")
    raise RuntimeError("round limit reached")


def run_subagent(client, name: str, prompt: str, run_tool=sources.run_tool, **extra) -> str:
    def run_calls(calls):
        results = []
        for call in calls:
            try:
                results.append(tool_result(call, run_tool(call.name, call.input)))
            except LookupError as exc:  # a wrong file name: the subagent can read this and correct itself
                results.append(tool_result(call, str(exc), failed=True))
        return results

    # Step 3: A new conversation with one message: the brief. The coordinator's history is not passed, and
    # what the subagent reads stays in here. Only its final text goes back.
    return talk(client, AGENTS[name], AGENTS[name]["tools"], prompt, run_calls, **extra)


def coordinate(client, question: str, run_calls, prompt: str = COORDINATOR["prompt"], **extra) -> str:
    return talk(client, {"prompt": prompt}, COORDINATOR["allowed_tools"], question, run_calls, **extra)


def missing_from(brief: str, reports: list[str]) -> list[str]:
    """Sources the research reports name that the brief leaves out."""
    return [s for s in sources.BY_SOURCE if any(s in r for r in reports) and s not in brief]


def research(client, question: str) -> tuple[str, list[dict]]:
    """Run the team. Returns the answer and a log of every Agent call."""
    log: list[dict] = []

    def run_calls(calls):
        results = []
        for call in calls:
            name, brief = call.input["subagent_type"], call.input["prompt"]
            # Step 2: Claude chose the subagent and wrote its brief. This code only carries the call out.
            print(f"[2] coordinator -> {name}: {call.input['description']}")
            reports = [e["report"] for e in log if e["agent"] in RESEARCHERS and e["ran"]]

            # Step 4: Check the synthesis brief before running it. If it leaves out findings, the subagent can't
            # know them, so refuse and say why. In the Agent SDK this check is a PreToolUse hook.
            lost = missing_from(brief, reports) if name == "synthesis" else []
            if name == "synthesis" and (lost or not reports):
                print(f"[4]   refused, the brief was: \"{brief[:60]}\"\n      findings left out: {len(lost)}")
                log.append({"agent": name, "brief": brief, "report": "", "ran": False})
                results.append(tool_result(call, "Not run. The subagent sees only your prompt. Put every finding in it, with "
                                                 f"source and date. Missing: {', '.join(lost) or 'all research'}", failed=True))
                continue

            try:
                report, failed = run_subagent(client, name, brief), False
            except RuntimeError as exc:
                report, failed = str(exc), True
            print(f"[3]   fresh context: 1 message, {len(brief)} characters\n      report back: {len(report)} characters")
            log.append({"agent": name, "brief": brief, "report": report, "ran": not failed, "known": reports})
            results.append(tool_result(call, report, failed))
        return results

    return coordinate(client, question, run_calls), log


def check(name: str, ok: bool) -> None:
    print(("PASS " if ok else "FAIL ") + name)


# ---- Scripted Claude: the replies in the order the code asks for them ----
def agent_call(block_id: str, name: str, task: str, brief: str):
    return tool_use(block_id, "Agent", {"subagent_type": name, "description": task, "prompt": brief})


def brief_with_findings(**request):
    """What a good coordinator does: copy the reports it received into the synthesis brief."""
    results = [r for m in request["messages"] if m["role"] == "user" and isinstance(m["content"], list) for r in m["content"]]
    reports = "\n".join(r["content"] for r in results if not r["is_error"])
    return reply("tool_use", agent_call("c4", "synthesis", "Combine the findings",
                                        f"Question: {QUESTION}\nFindings:\n{reports}\nAnswer in two sentences, keeping sources and dates."))


ANSWER = ("Staff who work at home two days a week resign less often: 28% less in a trial (example.org/studies/hybrid-trial, "
          "2025-03-10) and 25% less in a staff survey (council-staff-survey.pdf, 2025-01-20). New starters in fully remote teams "
          "received 20% less written feedback (mentoring-review.pdf, 2024-09-05).")
SCRIPT = [
    reply("tool_use", agent_call("c1", "web-search", "Studies on resignations",
                                 "Find studies on whether working from home changes how often staff resign. Give source and date.")),
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"})),
    reply("end_turn", text("- Two days a week at home: 28% fewer resignations in a randomised trial of 900 staff. "
                           "https://example.org/studies/hybrid-trial, 2025-03-10")),
    reply("tool_use", agent_call("c2", "document-analyst", "Internal survey and review",
                                 "Read council-staff-survey.pdf and mentoring-review.pdf. Report what they say about resignations and "
                                 "the mentoring of new starters. Give file name and date.")),
    reply("tool_use", tool_use("d1", "read_document", {"name": "council-staff-survey.pdf"}),
          tool_use("d2", "read_document", {"name": "mentoring-review.pdf"})),
    reply("end_turn", text("- Staff at home two or more days a week resigned 25% less often. council-staff-survey.pdf, 2025-01-20\n"
                           "- New starters in fully remote teams received 20% less written feedback. mentoring-review.pdf, 2024-09-05")),
    reply("tool_use", agent_call("c3", "synthesis", "Combine the findings", "Combine the findings above into a short answer.")),
    brief_with_findings,
    reply("end_turn", text(ANSWER)),
    reply("end_turn", text(ANSWER)),
]


def main() -> None:
    print(f"[1] coordinator's allowed tools: {', '.join(COORDINATOR['allowed_tools'])}")
    for name, agent in AGENTS.items():
        print(f"      {name}: {', '.join(agent['tools']) or 'no tools'}")

    answer, log = research(get_client(SCRIPT), QUESTION)

    # Step 5: The answer rests on what was in the synthesis brief, so check that brief, not only the answer.
    ran = [e for e in log if e["ran"]]
    reports = [e["report"] for e in ran if e["agent"] in RESEARCHERS]
    briefs = [e["brief"] for e in ran if e["agent"] == "synthesis"]
    print("[5] answer:\n" + textwrap.fill(answer, 56, initial_indent="      ", subsequent_indent="      ", break_on_hyphens=False))

    check("the coordinator's allowed tools include Agent (exam: Task)", "Agent" in COORDINATOR["allowed_tools"])
    check("it delegated to at least two research subagents", len({e["agent"] for e in ran} & set(RESEARCHERS)) >= 2)
    check("the synthesis brief contains every source found", bool(briefs) and not missing_from(briefs[-1], reports))
    check("no synthesis ran on a brief without the findings known by then", bool(briefs) and all(
        e["known"] and not missing_from(e["brief"], e["known"]) for e in ran if e["agent"] == "synthesis"))


if __name__ == "__main__":
    main()
