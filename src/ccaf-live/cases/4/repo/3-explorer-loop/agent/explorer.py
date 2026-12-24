"""
The exploring loop: stop_reason decides when the answer is done.

Claude explores the code with Grep, Glob and Read until it ends its turn.
  - Every call of a reply runs; long results are trimmed with a note.
  - Only "end_turn" with a text counts as an answer.

Run:
  python -m agent.explorer          scripted replies, no key needed
  python -m agent.explorer --live   real Claude (key in .env)
  python -m agent.explorer --live "Where is a booking saved?"
                                    your own question about the code
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field

from agent.normalizer import normalize_output
from agent.prompts import SYSTEM
from agent.tools import TOOLS, call_tool
from claude_env import MODEL

MAX_ROUNDS = 40  # safety net only: the scripted trace of the login takes 7


@dataclass
class Exploration:
    """What happened in one run. Check this, not how sure the answer sounds."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn with an answer
    stopped_by: str = ""  # the last stop_reason, or the limit
    rounds: int = 0
    calls: list[str] = field(default_factory=list)  # the calls that ran, in order: "Read web/login.py"
    messages: list[dict] = field(default_factory=list)  # the whole conversation

    def report(self) -> str:
        """What the engineer gets. Text from an unfinished run may help, but never without the warning."""
        if self.finished:
            return self.answer
        return f"UNFINISHED ({self.stopped_by}). Notes so far, not an answer: {self.answer or 'none'}"


def quiet(line: str) -> None:
    """The default log: say nothing."""


def words(response) -> str:
    return "".join(block.text for block in response.content if block.type == "text").strip()


def calls_in(response) -> list:
    return [block for block in response.content if block.type == "tool_use"]


def in_short(call) -> str:
    """Read accounts/users.py, offset 51"""
    given = call.input if isinstance(call.input, dict) else {}
    return f"{call.name} {', '.join([str(v) if i == 0 else f'{k} {v}' for i, (k, v) in enumerate(given.items())])}".strip()


def ask(client, messages: list[dict]):
    """One request. The API keeps nothing, so every round sends the same prompt and tools, and all messages so far."""
    return client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=TOOLS, messages=messages)


def run_calls(response, run: Exploration, log=quiet) -> list[dict]:
    """Run the calls of one reply. Returns one tool_result for each, in one list."""
    results = []

    #   Good practice: answer every tool call of a reply, in one message, each result tied to its call's id, failures included.

    #   Bad practice: running only the first call, or skipping the calls because Claude also wrote text: the next request is refused.

    # Step 4:

    for call in calls_in(response):
        # call_tool(name, args) runs Grep, Glob or Read inside codebase/boxoffice/; a failure comes back as {"error": ...}.
        result = call_tool(call.name, call.input)
        # normalize_output(name, result) makes the text Claude gets, cut short with a note when it is long.
        content, cut = normalize_output(call.name, result)
        # Each tool_result carries the tool_use_id of its call, and is_error is True when the tool failed.
        results.append({"type": "tool_result", "tool_use_id": call.id, "content": content, "is_error": "error" in result})
        # run.calls keeps each call that ran, such as "Read web/login.py", for the log and the checks.
        run.calls.append(in_short(call))
        log(f"[4]   {run.calls[-1]}{' -> error' if 'error' in result else ''}")
        if cut:
            log(f"[5]     {cut}, Claude is told so")
    return results


def explore_codebase(client, question: str, *, max_rounds: int = MAX_ROUNDS, log=quiet) -> Exploration:
    """Answer one question about the code in codebase/boxoffice/."""
    messages = [{"role": "user", "content": question}]
    run = Exploration(messages=messages)
    for round_no in range(1, max_rounds + 1):
        response = ask(client, messages)

        #   Good practice: Let stop_reason drive the loop: on "tool_use", run the calls and send the results back, even when the reply also has text.

        #   Bad practice: Deciding from Claude's text, or from a reply with no tool call, whether to go on: the loop stops too early or hands out a cut-off answer.

        # Step 3:

        run.rounds, run.stopped_by, run.answer = round_no, response.stop_reason, words(response)
        # beside marks a reply with text and calls together: the text is no reason to stop.
        beside = ", with text beside the calls" if run.answer and calls_in(response) else ""
        log(f"[3] round {round_no}: {response.stop_reason}{beside}")

        if response.stop_reason == "tool_use":
            results = run_calls(response, run, log)

            #   Good practice: Send the whole conversation every round: Claude's reply unchanged, then all its tool results in one user message, because the API remembers nothing.

            #   Bad practice: Leaving the reply or its results out of the messages list: the API refuses the request, or Claude starts blind and asks for the same files again.

            # Step 6:

            messages.append({"role": "assistant", "content": response.content})
            # All the results of the reply go in one user message, right after the reply that asked for them.
            messages.append({"role": "user", "content": results})
            if len(results) > 1:
                log(f"[6]   {len(results)} results go back in one message")
            # continue starts the next round, whose request to ask(client, messages) holds the whole conversation.
            continue

        #   Good practice: Treat a reply as the answer only when stop_reason is "end_turn" and it has text; report max_tokens or a refusal as unfinished.

        #   Bad practice: Taking "no tool call" as done (waits_for_no_tool_call) hands out an answer cut off mid-sentence by max_tokens.

        # Step 7:

        run.finished = response.stop_reason == "end_turn" and bool(run.answer)
        # An end_turn with no text is no answer either, and stopped_by says so in the report.
        if response.stop_reason == "end_turn" and not run.answer:
            run.stopped_by = "end_turn without a text"
        # No call of this reply runs: a call cut off by max_tokens can look whole.
        return run

    #   Good practice: Keep a round limit far above a normal run, only as a safety net, and report hitting it as unfinished, never as an answer.

    #   Bad practice: Using a cap of 10 rounds as the way to stop (MAX_ITERATIONS in before/) returns whatever Claude said last as if it were the answer.

    # Step 8:

    run.stopped_by = f"limit of {max_rounds} rounds"
    # The run goes back with Claude's last words as notes, never as an answer.
    return run


def main() -> None:
    from before.explorer import waits_for_a_word, waits_for_no_tool_call
    from claude_env import LIVE, get_client
    from demo.scripted_claude import claude, never_ends
    from evals.flow_check import FLOW, QUESTION, steps_read, steps_told
    from explain import explained

    say = explained({
        1: 'The old loop waits for a word. It can stand in a reply that still asks for files.',
        2: "Or the word never comes. Then this loop can't see that Claude has finished.",
        3: "The new loop reads one field, not the words. tool_use: Claude waits for results.",
        4: "Every call of a reply runs, also when there is text beside it.",
        5: "A long result is cut, and says how to get the rest. So Claude needn't guess.",
        6: "One result per call, all in one message. The next request holds everything.",
        7: "end_turn with a text is the answer. Any other end is reported as unfinished.",
        8: "The limit is a safety net, far above a normal run. Reaching it gives no answer.",
    })
    own = " ".join(word for word in sys.argv[1:] if not word.startswith("--"))
    question = own if LIVE and own else QUESTION

    def client(replies):
        return get_client([replies] * 100)  # the stand-in replies to whatever the code sends; --live ignores it

    def found(run: Exploration) -> str:
        return f"    steps read: {len(steps_read(run))} of {len(FLOW)}, steps in the answer: {len(steps_told(run))}"

    print(f"question: {question}")
    if not LIVE:
        print("\nBEFORE: the loop waits for a word")
        early = waits_for_a_word(client(claude("early word")), QUESTION, say)
        print(found(early))
        late = waits_for_a_word(client(claude("no word")), QUESTION, say)
        print(f"    {late.stopped_by} ends it, and this is returned:\n    \"{late.answer}\"\n{found(late)}")

    print("\nAFTER: the loop reads stop_reason")
    run = explore_codebase(client(claude("early word")), question, log=say)
    say(f"[7] {'the answer' if run.finished else 'no answer'}, ended by {run.stopped_by}:\n{run.report()}")
    if question == QUESTION:  # the check knows this one flow only
        print(found(run))
    if LIVE:
        return

    endless = explore_codebase(client(never_ends), QUESTION)
    say(f"[8] endless run: {endless.report().split('.')[0]}")

    print(f"\n{'Same replies, steps answered:':<31}BEFORE  AFTER")
    cut = waits_for_no_tool_call(client(claude("cut off")), QUESTION)
    for title, wording, old in (('"Summary so far" in round 4', "early word", early), ("the word never comes", "no word", late),
                                ("the answer is cut off", "cut off", cut)):
        new = explore_codebase(client(claude(wording)), QUESTION)
        print(f"  {title:<29}{len(steps_told(old))} of 6  {len(steps_told(new))} of 6{'' if new.finished else ', UNFINISHED'}")
    print("Last row, BEFORE: the other old loop, where no tool call means done.")


if __name__ == "__main__":
    main()
