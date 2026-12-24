"""
Send the exact error back, and don't retry what isn't there.

Three figures are read out of financial reports and checked in code.
  - A misread figure goes back to Claude with the exact error.
  - A figure the report doesn't give goes to a person, never a retry.

Run:
  python -m extraction.pipeline          scripted replies, no key needed
  python -m extraction.pipeline --live   real Claude (key in .env)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from backend import store
from claude_env import MODEL
from extraction.prompts import AGAIN, SYSTEM, feedback, first_request, lines_to_read
from schemas.financial_tool import FIGURES, TOOL, schema_errors
from validation.decide import MAX_RETRIES, PERSON, RETRY, SAVE, decide
from validation.figures import Findings, check, money

MAX_ASKS = 2  # a reply without a tool call is asked for once more
TOOL_CHOICE = {"type": "auto", "disable_parallel_tool_use": True}  # at most one call per reply
RIGHT, WRONG, REJECTED, WAITS = "saved, as printed", "saved, but wrong", "rejected", "waits for a person"


class NoRecord(RuntimeError):
    """Claude gave no usable record. The message says why."""


@dataclass
class Result:
    """One report at the end of the loop."""
    route: str  # SAVE or PERSON
    why: str
    record: dict | None
    found: Findings = field(default_factory=Findings)
    retries: int = 0


def quiet(line: str) -> None:
    """The default log: say nothing."""


# We define ask(): it returns the reply that holds a record and the tool call in it, and raises NoRecord when there is none.
def ask(client, messages: list[dict]):
    # why keeps the reason of the last failed ask; it starts as an empty text.
    why = ""

    # We ask at most MAX_ASKS (2) times, since a reply without a tool call is asked for once more; the _ means we don't need the number.
    for _ in range(MAX_ASKS):
        #   Good practice: when a reply has no tool call, read stop_reason first: ask again after end_turn, but stop on refusal or max_tokens, since the same request would stop the same way.

        #   Bad practice: reading response.content[0] as the tool call: the model may write text before the call, or make none, and the code crashes or reads the wrong block.

        # Step 2:

        # We send SYSTEM, the one TOOL and the messages so far to the model with client.messages.create(); TOOL_CHOICE allows at most one call per reply.
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=[TOOL],
                                          tool_choice=TOOL_CHOICE, messages=messages)

        # The record is the input of the tool_use block in response.content: next() takes the first one, or None when there is none.
        call = next((block for block in response.content if block.type == "tool_use"), None)

        # Only a reply that stopped for tool_use and holds a call counts: we return the reply and the call.
        if response.stop_reason == "tool_use" and call:
            return response, call

        # Otherwise we note why: "no tool call" when the reply ended (end_turn) or stopped for tool_use without a call, else the stop_reason itself (if ... else).
        why = "no tool call" if response.stop_reason in ("end_turn", "tool_use") else response.stop_reason

        # On a refusal, a max_tokens stop or a full context window, the same request would most likely stop the same way, so break ends the asks.
        if why in ("refusal", "max_tokens", "model_context_window_exceeded"):
            break

        # Otherwise we append AGAIN as a user message ("Your last reply had no usable record. Call the ... tool now.") for the next ask, if one is left.
        messages.append({"role": "user", "content": AGAIN})

    # No ask gave a record: we raise NoRecord with the reason in why.
    raise NoRecord(why)


def shown(record: dict) -> str:
    values = [money(v) if isinstance(v, (int, float)) else "null" if v is None else repr(v) for v in map(record.get, FIGURES)]
    return "revenue {}, expenses {}, net income {}".format(*values)


# We define extract_with_retry(): it extracts, checks, and sends the error back as long as a second look can help; it returns a Result (-> Result).
def extract_with_retry(client, report: str, max_retries: int = MAX_RETRIES, log=quiet) -> Result:
    # We start the messages list with one user message: first_request(report), the report and the ask to call the tool.
    messages = [{"role": "user", "content": first_request(report)}]

    # Nothing is known yet: no record, empty Findings() and 0 retries.
    record, found, retries = None, Findings(), 0

    # We try the loop below; a NoRecord from ask() jumps to the except at the end.
    try:
        # We go round until decide() says SAVE or PERSON (while True repeats until a return, or until ask() raises NoRecord).
        while True:
            # ask() sends the messages and returns the reply and its tool call.
            response, call = ask(client, messages)

            # We keep the last try's record in before, and the call's input as the new record (an empty dict when the input isn't a dict).
            before, record = record, call.input if isinstance(call.input, dict) else {}

            # We log the try's number and its three figures, written by shown().
            log(f"[2] try {retries + 1}: {shown(record)}")

            # check() compares the record with the report and returns Findings: the fixable and the absent problems.
            found = check(record, report)

            # We log each problem a second look can fix.
            for problem in found.fixable:
                log(f"[3] {problem}")

            # If both lists are empty, we log that every figure is printed and the sum holds.
            if not (found.fixable or found.absent):
                log("[3] each figure is printed, and the sum holds")

            # decide() says what to do now (SAVE, RETRY or PERSON) and why, from the findings, the record before, and the retries used.
            route, why = decide(record, found, before, retries, max_retries)

            # Anything but RETRY ends the loop: we return a Result with the route, the reason, the record, the findings and the retries.
            if route != RETRY:
                return Result(route, why, record, found, retries)

            #   Good practice: on a retry keep the source and the model's failed tool call in the conversation, and answer that call with a tool_result, is_error true, naming each exact error.

            #   Bad practice: sending a bare "try again" with no error named: the model can't tell what was wrong, so it often returns the same misread figure.

            # Step 4:

            # We count one more retry.
            retries += 1

            # The model's failed reply, response.content with its tool call, is appended to messages, so the report and the failed record stay in view.
            messages.append({"role": "assistant", "content": response.content})

            # The answer to that call is a tool_result with the same tool_use_id and is_error True; feedback(found.fixable, report) names each error and the lines to read.
            messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": call.id, "is_error": True,
                                                          "content": feedback(found.fixable, report)}]})

            # We log that a retry goes out as a tool_result with is_error.
            log(f"[4] retry {retries}: tool_result, is_error, with these lines to read again:")

            # We log each line of lines_to_read(report): the report's lines for the three figures, any of which can be the misread one.
            for line in lines_to_read(report):
                log(f"      {line}")
    except NoRecord as why:
        # No record came back: a person gets the report, starting from the last record if there was one.
        return Result(PERSON, f"no record ({why})", record, found, retries)


def process(client, report_id: str, report: str, log=quiet) -> Result:
    """One report to the end: its figures are saved, or a person gets it with everything that is known."""
    done = extract_with_retry(client, report, log=log)
    if done.route == SAVE:
        store.save(report_id, done.record)
        log(f"[5] saved (retries: {done.retries})")
        return done
    problems = done.found.absent + done.found.fixable
    store.hand_over(report_id, done.why, problems, done.record, done.retries)
    if done.found.absent:
        log(f"[6] {'; '.join(done.found.absent)}")
    log(f"[{6 if done.found.absent else 5}] to a person (retries: {done.retries}): {done.why}")
    return done


def one_try(client, report_id: str, report: str) -> str:
    """The system before the change: one request, the same check, and any error rejects the report."""
    try:
        _, call = ask(client, [{"role": "user", "content": first_request(report)}])
    except NoRecord as why:
        return f"REJECTED: no record ({why})"
    found = check(call.input, report)
    if problems := found.fixable + found.absent:
        fits = "doesn't fit the schema" if schema_errors(call.input) else "fits the schema"
        return f"{fits}, REJECTED:\n      " + "; ".join(problems)
    store.save(report_id, call.input)
    return "saved"


#   Good practice: judge an extraction pipeline by comparing the saved values with what a person read, not by how few records it rejected.

#   Bad practice: counting only rejections: a change that saves more records looks better even when some saved figures are wrong, and nobody finds out.

# We define outcomes(): it gives each report its outcome, as a dict (-> dict[str, str]), against the figures a person read (labels).
def outcomes(report_ids, labels: dict, rest: str) -> dict[str, str]:
    # Step 7:

    # A saved report (r in store.SAVED) is RIGHT when its figures equal the label and WRONG when not; any other gets rest (rejected or waiting); the braces are a short for loop that builds a dict.
    return {r: (RIGHT if store.SAVED[r] == labels[r] else WRONG) if r in store.SAVED else rest for r in report_ids}


def main() -> None:
    from claude_env import LIVE, get_client
    from demo import scripted_reports as demo
    from explain import explained
    from reports.reader import read_labels, read_reports

    say = explained({
        1: "The schema says which fields there are. It can't say that three figures have to add up.",
        2: "The report goes in, a tool call comes out. The call's input is the record.",
        3: "Code looks for each figure in the report and does the sum. The message names what is wrong.",
        4: "The failed call stays in the conversation. Its result is the error and the lines to read again.",
        5: "The loop ends when the checks pass, when the same figures come back, or at the limit.",
        6: "Asking again can't find what the report doesn't give. So no retry: a person gets the question.",
        7: "What was saved is compared with what a person read. A wrong saved figure would be the worst result.",
    })
    reports, labels = read_reports(), read_labels()

    print("BEFORE: one try per report, and any error rejects it")
    figure = TOOL["input_schema"]["properties"]["netIncome"]["type"]
    say(f"[1] {TOOL['name']}, strict: a figure is a {' or '.join(figure)}")
    store.reset()
    client = get_client(demo.ONE_TRY)
    for report_id, report in reports.items():
        print(f"  {report_id} {one_try(client, report_id, report)}")
    before = outcomes(reports, labels, REJECTED)

    print("\nAFTER: the same reports, with a retry that says what is wrong")
    store.reset()
    client = get_client(demo.WITH_RETRY)
    for report_id, report in reports.items():
        print(f"\n{report_id} {report.splitlines()[0]}")
        process(client, report_id, report, log=say)
    after = outcomes(reports, labels, WAITS)

    print()
    say(f"[7] {'':<20}before  after")
    for name in (REJECTED, WRONG, RIGHT, WAITS):
        print(f"    {name:<20}{Counter(before.values())[name]:>6}{Counter(after.values())[name]:>7}")
    if not LIVE:
        print("\nThe replies are scripted. Add --live to see what Claude does.")


if __name__ == "__main__":
    main()
