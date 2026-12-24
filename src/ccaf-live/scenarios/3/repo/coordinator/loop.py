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


#   Good practice: write every fact a subagent needs, such as a budget or a deadline, into the prompt you give it, because a subagent sees only that prompt, not the coordinator's chat.

#   Bad practice: assuming a subagent heard the user's chat with the coordinator: it researches without the budget, and its findings may not fit the user's limits.

# We define delegate(): it runs the subagent of one Agent call and returns its tool result; a subagent that stops early gives a failed result, and the other calls still run (-> dict).
def delegate(client, call, log=quiet) -> dict:
    # Step 2:

    # We look up the subagent in TEAM by the call's subagent_type, and take the prompt the coordinator wrote for it.
    who, prompt = TEAM[call.input["subagent_type"]], call.input["prompt"]

    # We log the call's short description.
    log(f"[2] coordinator calls Agent: {call.input['description']}")

    # We run the subagent inside try, so the except below can catch AgentStopped when it stops early.
    try:
        # run_subagent(client, who, prompt, log=log) runs it on that prompt alone; we return its answer wrapped by tool_result(call, ...) as an ordinary tool result.
        return tool_result(call, run_subagent(client, who, prompt, log=log))
    except AgentStopped as exc:
        # We return a failed tool result (failed=True) that says the subagent stopped early and its topic is not covered; the other calls still run.
        return tool_result(call, f"This subagent stopped early ({exc}). Its topic is not covered.", failed=True)


# We define run_coordinator(): the coordinator's loop, which returns an Answer; run_calls gets all Agent calls of one reply (decompose.py checks the plan there, recovery.py adds the failures).
def run_coordinator(client, request: str, *, system: str, tool: dict, run_calls=None, log=quiet) -> Answer:
    # If no run_calls is passed, `or` gives a lambda (a small nameless function) that runs the calls one by one with delegate(client, call, log).
    run_calls = run_calls or (lambda calls: [delegate(client, call, log) for call in calls])

    #   Good practice: give a coordinator only the Agent tool when its job is to delegate, so the one way it can gather evidence is through the subagents it starts.

    #   Bad practice: giving the coordinator a search tool as well, "to save time": it can answer from one quick search of its own, and the team you built goes unused.

    # Step 1:

    # We start the messages list with one user message: the request.
    messages = [{"role": "user", "content": request}]

    # We log the request.
    log(f"[1] user: {request}")

    # We log the coordinator's one tool, tool["name"], which is Agent.
    log(f"[1] coordinator's only tool: {tool['name']}")

    # We start delegated at 0; it will count the Agent calls of every round.
    delegated = 0

    # We go round at most MAX_ROUNDS times (`_` because the round number isn't used).
    for _ in range(MAX_ROUNDS):
        # We send the system prompt, the one tool and all the messages so far to the model with client.messages.create().
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=[tool],
                                          messages=messages)

        # We append the model's reply (response.content) to messages as an assistant turn.
        messages.append({"role": "assistant", "content": response.content})

        # If the model isn't waiting for tool results (stop_reason is not "tool_use"), break leaves the loop.
        if response.stop_reason != "tool_use":
            break

        # We keep the reply's tool_use blocks, its Agent calls (the brackets are a short for loop).
        calls = [block for block in response.content if block.type == "tool_use"]

        # run_calls(calls) returns one result for each call, and we append all of them in one user message.
        messages.append({"role": "user", "content": run_calls(calls)})

        # We add this round's number of calls to delegated.
        delegated += len(calls)

    #   Good practice: count the subagent calls in code and warn when an answer came with none; never take a confident answer as proof that any research was done.

    #   Bad practice: accepting the coordinator's final text without checking that it started any subagent: an answer from memory then passes as research.

    # Step 6:

    # The turn finished normally only when stop_reason is "end_turn"; we keep True or False in finished.
    finished = response.stop_reason == "end_turn"

    # why says why the loop stopped: "round limit" if the model still asked for tools, else its stop_reason (`if … else`).
    why = "round limit" if response.stop_reason == "tool_use" else response.stop_reason

    # "".join glues the text blocks of the last reply into one text.
    text = "".join(b.text for b in response.content if b.type == "text")

    # If the turn finished, its text is the answer; otherwise the answer says why it stopped early (`if … else`).
    answer = text if finished else f"[stopped early: {why}]"

    # We log the answer.
    log(f"[6] answer: {answer}")

    # If delegated is 0 (no Agent call was made), nothing in the answer was researched, so we log a warning.
    if not delegated:
        log("[6] WARNING: no subagent was started, so nothing in this answer was researched")

    # We return an Answer with the text, whether the turn finished and the number of Agent calls.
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
