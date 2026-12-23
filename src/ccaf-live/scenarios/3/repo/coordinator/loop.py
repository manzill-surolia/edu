"""
S3.1 · Coordinator and subagents: nothing is shared by itself
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Hub and spoke: the coordinator delegates, collects and answers.
    Subagents never talk to each other.
  - A subagent starts with an empty conversation. All it knows is its
    system prompt and the prompt the coordinator wrote, so findings for
    synthesis must be IN it.
  - Exam answer: a coordinator can only start subagents if its
    allowedTools includes "Task". Today: the tool is named "Agent"
    ("Task" still works as an alias), and allowedTools pre-approves it.
  - Only a subagent's last message comes back. The pages it read stay
    behind.
  - A good prompt for a subagent gives the goal and what a good answer
    needs, not a list of steps, so it can adapt to what it finds.

KEY IDEAS
  - One exception today: a subagent of type "fork" does copy the
    conversation, and gets the coordinator's tools; sdk_team.py denies
    it with Agent(fork). The others start empty; in the Agent SDK they
    can also load the project's CLAUDE.md.
  - Distractor: "synthesis can see what the other subagents found".
    Wrong: if the findings aren't passed on, it has nothing to work with
    and may fill the hole from memory.
  - Distractor: "subagents share one memory between calls". Wrong: every
    call starts a new conversation, also for the same subagent. (Exam
    answer. Today Claude Code can resume a finished subagent with
    SendMessage, history included, or give it a lasting folder with the
    memory field. The code here uses neither.)
  - Distractor: "let subagents message each other to save a step". Wrong
    here: then no one sees the whole run or handles its errors in one
    place.

RUN
  python -m coordinator.loop          scripted replies, no key needed
  python -m coordinator.loop --live   real Claude (key in .env)
  (the same team on the Agent SDK: python -m coordinator.sdk_team)
"""

from __future__ import annotations

from dataclasses import dataclass

from claude_env import MODEL
from coordinator.agent_tool import agent_tool, tool_result
from subagents.runner import MAX_ROUNDS, AgentStopped, quiet, run_subagent
from subagents.team import TEAM

SYSTEM = ("You coordinate a research team. Delegate the research with the Agent tool; don't answer from memory. "
          "A subagent sees only the prompt you write, so include every fact it needs. Give the synthesis subagent "
          "the other subagents' findings in full, with their urls and dates. Then answer the user briefly, with urls.")


@dataclass
class Answer:
    text: str
    finished: bool  # True only when Claude ended its turn normally
    delegated: int  # how many Agent calls it made


def delegate(client, call, log=quiet) -> dict:
    """Run the subagent of one Agent call. One that stops early says so; it doesn't sink the others."""
    # Step 2: Each Agent call names a subagent and carries the full prompt the coordinator wrote for it. The
    # subagent's answer comes back as an ordinary tool result.
    who, prompt = TEAM[call.input["subagent_type"]], call.input["prompt"]
    log(f"[2] coordinator calls Agent: {call.input['description']}")
    try:
        return tool_result(call, run_subagent(client, who, prompt, log=log))
    except AgentStopped as exc:
        return tool_result(call, f"This subagent stopped early ({exc}). Its topic is not covered.", failed=True)


def run_coordinator(client, request: str, *, system: str, tool: dict, run_calls=None, log=quiet) -> Answer:
    """The coordinator's loop. run_calls takes all Agent calls of one reply and returns one result for each: S3.2
    checks the plan there, S3.5 adds the failures. Left out, the calls simply run one by one."""
    run_calls = run_calls or (lambda calls: [delegate(client, call, log) for call in calls])

    # Step 1: The coordinator has one tool, Agent. It can't search, so all evidence has to come from subagents.
    messages = [{"role": "user", "content": request}]
    log(f"[1] user: {request}")
    log(f"[1] coordinator's only tool: {tool['name']}")

    delegated = 0
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=[tool],
                                          messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            break
        calls = [block for block in response.content if block.type == "tool_use"]
        messages.append({"role": "user", "content": run_calls(calls)})  # all results in one message
        delegated += len(calls)

    # Step 6: The coordinator writes the answer from the messages it was sent back. Nothing forces it to
    # delegate, so an answer without any research behind it gets a warning.
    finished = response.stop_reason == "end_turn"
    why = "round limit" if response.stop_reason == "tool_use" else response.stop_reason
    text = "".join(b.text for b in response.content if b.type == "text")
    answer = text if finished else f"[stopped early: {why}]"
    log(f"[6] answer: {answer}")
    if not delegated:
        log("[6] WARNING: no subagent was started, so nothing in this answer was researched")
    return Answer(answer, finished, delegated)


def main() -> None:
    from claude_env import get_client
    from demo import budget_question
    from demo.terminal import narrow
    from explain import explained

    say = narrow(explained({
        1: "The coordinator has no search tool of its own. To get evidence, it has to start subagents.",
        2: "The coordinator writes a prompt for the subagent. A fact that isn't in there, such as the budget, stays unknown to it.",
        3: "That prompt is the one message. What the user and other subagents said isn't passed on by itself.",
        4: "The subagent works in its own loop, with only the tools of its role. What it reads stays in its own conversation.",
        5: "Only the last message goes back. The pages it read are dropped, which keeps the coordinator's context small.",
        6: "The answer is written from what the subagents sent back. If none was started, code warns that nothing was researched.",
    }))
    client = get_client(budget_question.SCRIPT)
    tool = agent_tool("web-search", "document-analysis", "synthesis")

    def run_calls(calls: list) -> list[dict]:
        results = []
        for call in calls:
            results.append(delegate(client, call, say))
            knows = "yes" if budget_question.MENTIONS_BUDGET.search(call.input["prompt"]) else "no"
            say(f"      did its prompt name the budget? {knows}")
        return results

    run_coordinator(client, budget_question.REQUEST, system=SYSTEM, tool=tool, run_calls=run_calls, log=say)


if __name__ == "__main__":
    main()
