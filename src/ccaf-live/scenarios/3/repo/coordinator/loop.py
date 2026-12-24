"""
A coordinator and its subagents: nothing is shared by itself.

The coordinator's only tool is Agent; each call starts a subagent.
  - A subagent sees only the prompt the coordinator wrote for it.
  - Only its last message comes back, as a tool result.

Run:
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
    # Step 2: Run each Agent call as a subagent: subagent context must be explicitly provided in the prompt.
    #
    #   The user told the coordinator that Rivermouth can spend $2 million a year, but a subagent never sees that conversation: if the prompt the coordinator writes leaves the budget out, the subagent simply doesn't know it.
    #
    #   Good practice: write every fact a subagent needs, such as a budget or a deadline, into the prompt you give it, because a subagent sees only that prompt, not the coordinator's chat.
    #   Bad practice: assuming a subagent heard the user's chat with the coordinator: it researches without the budget, and its findings may not fit the user's limits.
    #
    #   So each Agent call carries the subagent's name and its whole task in the prompt field, and delegate(client, call, log) hands exactly that prompt to the subagent.
    # The call names the subagent in subagent_type, and TEAM[...] gives its definition; the prompt field is the task.
    who, prompt = TEAM[call.input["subagent_type"]], call.input["prompt"]
    log(f"[2] coordinator calls Agent: {call.input['description']}")
    try:
        # run_subagent(client, who, prompt, log=log) runs it on that prompt alone; tool_result(call, ...) sends its answer back as an ordinary tool result.
        return tool_result(call, run_subagent(client, who, prompt, log=log))
    except AgentStopped as exc:
        # A subagent that stops early becomes a failed tool result that says its topic is not covered, and the other calls still run.
        return tool_result(call, f"This subagent stopped early ({exc}). Its topic is not covered.", failed=True)


def run_coordinator(client, request: str, *, system: str, tool: dict, run_calls=None, log=quiet) -> Answer:
    """The coordinator's loop.

    run_calls takes all Agent calls of one reply and returns one result
    for each: coordinator/decompose.py checks the plan there, and
    coordinator/recovery.py adds the failures.
    Left out, the calls simply run one by one.
    """
    run_calls = run_calls or (lambda calls: [delegate(client, call, log) for call in calls])

    # Step 1: Make sure the coordinator agent delegates: give it one tool only, the Agent tool, which spawns subagents.
    #
    #   A coordinator that could search the web itself might skip its team and answer alone; with Agent as its only tool, every piece of evidence on Rivermouth's summer heat has to come from a subagent it starts.
    #
    #   Good practice: give a coordinator only the Agent tool when its job is to delegate, so the one way it can gather evidence is through the subagents it starts.
    #   Bad practice: giving the coordinator a search tool as well, "to save time": it can answer from one quick search of its own, and the team you built goes unused.
    #
    #   So every request the coordinator sends to Claude carries tools=[tool], the one Agent tool that agent_tool(*names) wrote: run_coordinator(client, request, system, tool, run_calls, log) starts it.
    # The conversation starts with the user's request alone; each round below sends it with tools=[tool], so Agent is all the coordinator has.
    messages = [{"role": "user", "content": request}]
    # The log shows the request and the coordinator's one tool, tool["name"], which is Agent.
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

    # Step 6: Do the result aggregation in the coordinator: take its answer, and warn if nothing was delegated.
    #
    #   Nothing forces the coordinator to use its team: asked about Rivermouth's heat plan, it could answer from memory, and that answer would read just as sure as one built on the subagents' findings.
    #
    #   Good practice: count the subagent calls in code and warn when an answer came with none; never take a confident answer as proof that any research was done.
    #   Bad practice: accepting the coordinator's final text without checking that it started any subagent: an answer from memory then passes as research.
    #
    #   So the coordinator writes the answer from the results its subagents sent back, and code warns when it made no Agent call: run_coordinator(client, request, system, tool, run_calls, log) returns Answer(text, finished, delegated).
    # The answer counts only when Claude ended its turn normally (end_turn); after max_tokens or the round limit, code names the reason instead.
    finished = response.stop_reason == "end_turn"
    why = "round limit" if response.stop_reason == "tool_use" else response.stop_reason
    text = "".join(b.text for b in response.content if b.type == "text")
    answer = text if finished else f"[stopped early: {why}]"
    log(f"[6] answer: {answer}")
    # delegated counts the Agent calls of every round; at zero, nothing in the answer was researched, and code says so.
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
