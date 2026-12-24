"""
C6.2 · Send the exact error back, and don't retry what isn't there
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - A record can fit the JSON schema and still be wrong. Figures that
    don't add up are a semantic error: the schema can't see it, a check
    in code can.
  - A useful retry gives Claude three things: the document, the failed
    record and the exact error.
  - A retry fixes a misread value or a wrong format. It can't fix what
    the document doesn't say.
  - Ask for the printed value and for Claude's own sum. When the two
    differ, something was misread or the document is wrong.
  - Retries have a limit. What is left goes to a person.

KEY IDEAS
  - The failed call stays in the conversation. Its tool_result, marked
    is_error, carries the error and the lines to read again.
  - Distractor: "ask again with firmer instructions". Wrong: Claude
    doesn't learn which figure failed, so it has nothing new to check.
  - Distractor: "the sum is easy, so let code fill in the net income".
    Wrong: a failed sum doesn't say which figure is wrong. With a
    misread revenue, two wrong figures end up in the books.
  - Distractor: "retry until no figure is null". Wrong: the report may
    not have it, and a model that is pressed may make one up.

RUN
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


def ask(client, messages: list[dict]):
    """The reply that holds a record, and the tool call in it. Raises NoRecord when there is none."""
    why = ""
    for _ in range(MAX_ASKS):
        # Step 2: One request, one tool call: its input is the record. The exam forces the call with tool_choice
        # {"type": "tool", "name": ...}. Newer models, the default here too, answer that with a 400 error, so the
        # request asks for the call in words and the code checks that it came.
        response = client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=[TOOL],
                                          tool_choice=TOOL_CHOICE, messages=messages)
        call = next((block for block in response.content if block.type == "tool_use"), None)
        if response.stop_reason == "tool_use" and call:
            return response, call

        why = "no tool call" if response.stop_reason in ("end_turn", "tool_use") else response.stop_reason
        if why in ("refusal", "max_tokens", "model_context_window_exceeded"):
            break  # the same request would most likely stop the same way
        messages.append({"role": "user", "content": AGAIN})
    raise NoRecord(why)


def shown(record: dict) -> str:
    values = [money(v) if isinstance(v, (int, float)) else "null" if v is None else repr(v) for v in map(record.get, FIGURES)]
    return "revenue {}, expenses {}, net income {}".format(*values)


def extract_with_retry(client, report: str, max_retries: int = MAX_RETRIES, log=quiet) -> Result:
    """Extract, check, and send the error back as long as a second look can help."""
    messages = [{"role": "user", "content": first_request(report)}]
    record, found, retries = None, Findings(), 0
    try:
        while True:
            response, call = ask(client, messages)
            before, record = record, call.input if isinstance(call.input, dict) else {}
            log(f"[2] try {retries + 1}: {shown(record)}")
            found = check(record, report)
            for problem in found.fixable:
                log(f"[3] {problem}")
            if not (found.fixable or found.absent):
                log("[3] each figure is printed, and the sum holds")
            route, why = decide(record, found, before, retries, max_retries)
            if route != RETRY:
                return Result(route, why, record, found, retries)

            # Step 4: The retry. The report and the failed call stay in the conversation, as they were. The call gets
            # its result: is_error, the exact error, and the lines to read again. So Claude has all three at hand.
            retries += 1
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": call.id, "is_error": True,
                                                          "content": feedback(found.fixable, report)}]})
            log(f"[4] retry {retries}: tool_result, is_error, with these lines to read again:")
            for line in lines_to_read(report):
                log(f"      {line}")
    except NoRecord as why:  # a person starts from the last record, if there was one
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


def outcomes(report_ids, labels: dict, rest: str) -> dict[str, str]:
    # Step 7: Compare what was saved with the figures a person read in the reports. "It passed the check" is not the
    # proof: a wrong figure that was saved is worse than a report that waits.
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
