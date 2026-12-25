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


# run_calls(): runs every tool call of one reply and returns one tool_result for each, all in one list.
#   def run_calls(...)  makes a function with this name; explore_codebase()
#                       and the loops in before/explorer.py call it
#   response            input: the model's reply, with its tool_use blocks
#   run: Exploration    input: the run so far; each call is added to
#                       run.calls, "Read web/login.py"
#   log=quiet           where the log goes; quiet writes it nowhere
#   -> list[dict]       returns a list: one tool_result for each call
def run_calls(response, run: Exploration, log=quiet) -> list[dict]:
    # We start the list results empty; it will hold one tool_result per call.
    results = []

    #   Good practice: answer every tool call of a reply, in one message, each result tied to its call's id, failures included.

    #   Bad practice: running only the first call, or skipping the calls because the model also wrote text: the next request is refused.

    # Step 4:

    # We go through every tool_use block of the reply; calls_in(response) picks them out of response.content.
    for call in calls_in(response):
        # call_tool(name, args) runs Grep, Glob or Read inside codebase/boxoffice/; a failure comes back as a result too, {"error": ...}.
        result = call_tool(call.name, call.input)

        # normalize_output() makes the text the model gets, cut short with a note when it is long.
        #   content, cut = ...  fills two names from the two results
        #   content             the text the model gets
        #   cut                 a short note for the log, "" when nothing
        #                       was cut
        content, cut = normalize_output(call.name, result)

        # We add a tool_result that carries the tool_use_id of its call, so the model can match them.
        #   "tool_use_id": call.id      the id of the call it answers
        #   "content": content          the text the model gets
        #   "is_error": "error" in ...  True when the tool failed
        results.append({"type": "tool_result", "tool_use_id": call.id, "content": content, "is_error": "error" in result})

        # run.calls keeps each call that ran, written short by in_short(), such as "Read web/login.py", for the log and the checks.
        run.calls.append(in_short(call))

        # If the tool failed ("error" is in the result), error_note is " -> error" for the log.
        if "error" in result:
            error_note = " -> error"
        else:
            # If not, error_note is "", so the log adds nothing after the call.
            error_note = ""

        # We log the call under step 4 (`[-1]` is the last item of the list), with the note after it.
        log(f"[4]   {run.calls[-1]}{error_note}")

        # If the result was cut, we log the note under step 5: the result itself tells the model so.
        if cut:
            log(f"[5]     {cut}, Claude is told so")

    # We return the tool_results of all the calls, in one list.
    return results


# explore_codebase(): answers one question about the code in codebase/boxoffice/, round by round, until stop_reason or the round limit ends it.
#   def explore_codebase(...)  makes a function with this name; main()
#                              runs it, and so do the tests
#   client                     the connection to the model
#   question: str              input: "Trace the authentication flow
#                              from login endpoint to database."
#   *                          the inputs after it are given by name
#   max_rounds: int            input: the most rounds it may go
#   = MAX_ROUNDS               when it is left out: 40
#   log=quiet                  where the log goes; quiet writes it nowhere
#   -> Exploration             returns an Exploration: what happened
def explore_codebase(client, question: str, *, max_rounds: int = MAX_ROUNDS, log=quiet) -> Exploration:
    # The conversation starts with one user message: the question.
    messages = [{"role": "user", "content": question}]

    # run keeps what happens; it holds the same messages list, so every message added below is in run.messages too.
    run = Exploration(messages=messages)

    # We go round after round, counting from 1, at most max_rounds times (range stops before its end, hence the + 1).
    for round_no in range(1, max_rounds + 1):
        # ask() sends the system prompt, the tools and all messages so far to the model with client.messages.create(), and returns its reply.
        response = ask(client, messages)

        #   Good practice: Let stop_reason drive the loop: on "tool_use", run the calls and send the results back, even when the reply also has text.

        #   Bad practice: Deciding from the model's text, or from a reply with no tool call, whether to go on: the loop stops too early or hands out a cut-off answer.

        # Step 3:

        # We note the round's number in run.rounds.
        run.rounds = round_no

        # We note why the reply ended, its stop_reason, in run.stopped_by.
        run.stopped_by = response.stop_reason

        # We note the reply's text in run.answer, which words(response) joins from the reply's text blocks.
        run.answer = words(response)

        # If the reply has text and calls together (calls_in(response) is not empty), beside says so for the log: the text is no reason to stop.
        if run.answer and calls_in(response):
            beside = ", with text beside the calls"
        else:
            # If not, beside is "", so the log adds nothing after the stop_reason.
            beside = ""

        # We log the round and its stop_reason under step 3.
        log(f"[3] round {round_no}: {response.stop_reason}{beside}")

        # If stop_reason is "tool_use", the model asks for tools: we run them, send the results back and go on.
        if response.stop_reason == "tool_use":
            # run_calls() runs every call of the reply and returns their tool_results.
            results = run_calls(response, run, log)

            #   Good practice: Send the whole conversation every round: the model's reply unchanged, then all its tool results in one user message, because the API remembers nothing.

            #   Bad practice: Leaving the reply or its results out of the messages list: the API refuses the request, or the model starts blind and asks for the same files again.

            # Step 6:

            # We add the model's reply to messages unchanged, as an assistant message: response.content holds its text and tool_use blocks.
            messages.append({"role": "assistant", "content": response.content})

            # All the results of the reply go in one user message, right after the reply that asked for them.
            messages.append({"role": "user", "content": results})

            # If the reply had more than one call, we log that their results go back in one message.
            if len(results) > 1:
                log(f"[6]   {len(results)} results go back in one message")

            # continue starts the next round, whose request to ask(client, messages) holds the whole conversation.
            continue

        #   Good practice: Treat a reply as the answer only when stop_reason is "end_turn" and it has text; report max_tokens or a refusal as unfinished.

        #   Bad practice: Taking "no tool call" as done (waits_for_no_tool_call) hands out an answer cut off mid-sentence by max_tokens.

        # Step 7:

        # Any other stop_reason ends the loop; the run is finished only when it is "end_turn" and the reply has text (bool() makes the text True or False).
        run.finished = response.stop_reason == "end_turn" and bool(run.answer)

        # An end_turn with no text is no answer either, and stopped_by says so in the report.
        if response.stop_reason == "end_turn" and not run.answer:
            run.stopped_by = "end_turn without a text"

        # We return the run; no call of this reply runs, because a call cut off by max_tokens can look whole.
        return run

    #   Good practice: Keep a round limit far above a normal run, only as a safety net, and report hitting it as unfinished, never as an answer.

    #   Bad practice: Using a cap of 10 rounds as the way to stop (MAX_ITERATIONS in before/) returns whatever the model said last as if it were the answer.

    # Step 8:

    # The loop ran out of rounds: stopped_by names the limit of max_rounds.
    run.stopped_by = f"limit of {max_rounds} rounds"

    # The run goes back with the model's last words as notes, never as an answer: finished stays False.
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
