"""
C5.4 · Recover a batch: only what failed, each with its own fix
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Every result of a batch carries the custom_id of its request. That
    is how you find what failed, in whatever order the results come.
  - Send again only the failed requests. The answers you have are paid.
  - Look at the cause first. An input over the context window fails the
    same way each time, until you cut it into chunks.
  - An expired request, or one the server could not do, goes out again
    as it was. A request with a mistake needs a person.
  - A batch costs half as much and may take up to 24 hours. A retry
    batch takes its time too, so plan for it.

KEY IDEAS
  - A pull request in three chunks is done when all three are there.
  - Distractor: "give the failed requests more max_tokens". Wrong here:
    that is room for the answer. The input stays too long.
  - Distractor: "run the whole batch once more, to be safe". Wrong: you
    pay twice for the good answers, and what was too long still is.
  - Distractor: "match the results by their position". Wrong: they come
    in any order, so go by the custom_id.

RUN
  python -m recovery.run          a pretend API, no key needed
  python -m recovery.run --live   a small night, and its retry batch
                                  goes to real Claude
"""

from __future__ import annotations

from collections import Counter

from recovery.batches import counter, counts, first_batch, wait
from recovery.causes import FIX, PERSON
from recovery.chunks import chunks, take_apart
from recovery.night import Night, Plan
from recovery.report import lines, report
from recovery.request import custom_id, read_id


EXAMPLE = 1064  # freight in France. The README follows the same pull request


def count_words(words: list[str]) -> list[str]:
    return [f"{n} {word}" for word, n in Counter(words).most_common()]


def retry(client, night: Night, requests: list[dict], log=print):
    # Step 6: The retry batch holds the failures and nothing else. A chunk has its place in its custom_id, so its
    # answer finds the way back to its pull request, like every other one.
    batch = client.messages.batches.create(requests=requests)
    log(f"    sent: {batch.id} (most end within an hour)")
    batch = wait(client, batch.id)
    night.read(client.messages.batches.results(batch.id))
    return batch


def show_failures(night: Night, results: list, log) -> None:
    """What the API says about the failures, then what our own causes say, with the fix for each."""
    failed = [tries[-1].cause for tries in night.tries.values() if tries[-1].cause]
    log(f"[3] {len(failed)} failed. The API's error types:")
    for line in count_words([entry.result.error.error.type for entry in results if entry.result.type == "errored"]):
        log(f"      {line}")
    log("[4] with the tokens counted: cause -> what goes out")
    for line in count_words([f"{cause} -> {FIX.get(cause, PERSON)}" for cause in failed]):
        log(f"      {line}")


def show_chunks(night: Night, plan: Plan, log) -> None:
    """One pull request that goes out in chunks, chunk by chunk: EXAMPLE, or else the first one."""
    cut = [parts for request in plan.requests if (parts := read_id(request["custom_id"]))[2]]
    if not cut:
        return
    number, _, of = next((parts for parts in cut if parts[0] == EXAMPLE), cut[0])
    pull = night.pulls[number]
    log(f"[5] {custom_id(number)}, {pull.path}:\n    {night.tries[custom_id(number)][-1].detail}")
    for k, chunk in enumerate(chunks(pull.source, of), 1):
        unit = custom_id(number, k, of)
        log(f"      {unit}: {chunk.names[0]} to {chunk.names[-1]}, {night.count(night.request(unit)):,} tokens")


def show_long_files(night: Night, plan: Plan, log) -> None:
    """Which long files are whole again, and is there a test for every function in them?"""
    long = sorted({read_id(request["custom_id"])[0] for request in plan.requests if read_id(request["custom_id"])[2]})
    whole = [number for number in long if night.tests(number)]
    log(f"[7] {len(whole)} of {len(long)} long files have all their chunks")
    every = sum(len(take_apart(night.pulls[number].source)[1]) for number in whole)
    log(f"    {every - sum(len(night.untested(number)) for number in whole):,} of their {every:,} functions have a test")
    for unit in (unit for number in long if number not in whole for unit in night.units(number)):
        log(f"      {unit}: {'good' if night.good(unit) else night.tries[unit][-1].cause}")


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.pretend_api import SMALL_NIGHT, TROUBLE, PretendAPI
    from explain import explained
    from pull_requests.backlog import backlog

    say = explained({
        1: "One request for each pull request. The results don't bring it back, so its number goes into the custom_id.",
        2: "ended means finished, not successful. The results come in any order, so read each one by its custom_id.",
        3: "The error type is the first hint. One type can have two causes: a file that is too long, or a mistake.",
        4: "Counting the tokens tells the two apart. The same request again helps only when nothing was wrong with it.",
        5: "Cut between two functions, never inside one. Every chunk gets the top of the file, and room for its answer.",
        6: "Only what failed goes out again. The answers that are there are paid for, so they stay.",
        7: "A pull request is done when all its chunks are good. succeeded only says that the request ran.",
        8: "Count pull requests, not requests. What is still open stays on the list, with the reason.",
    })
    pulls = [pull for pull in backlog() if not LIVE or pull.number in SMALL_NIGHT]
    api = PretendAPI(TROUBLE)  # it plays the first batch, with --live too: that one has to fail
    requests = first_batch(pulls)
    say(f"[1] {len(requests)} requests, {requests[0]['custom_id']} to {requests[-1]['custom_id']}")
    first = wait(api, api.messages.batches.create(requests=requests).id)
    results = list(api.messages.batches.results(first.id))

    client = get_client([]) if LIVE else api
    night = Night(pulls, api.window, counter(client))
    came = night.read(results)
    say(f"[2] ended: {counts(first)}")
    print(f"    first to come back: {', '.join(came[:3])}")

    if not LIVE:
        print("\nBEFORE: send the whole batch again, as it was")
        old = PretendAPI(TROUBLE)
        again = Night(pulls, old.window, counter(old))
        for _ in range(2):
            batch = wait(old, old.messages.batches.create(requests=requests).id)
            again.read(old.messages.batches.results(batch.id))
        twice = sum(all(done.code for done in tries) for tries in again.tries.values())
        print(f"    {len(requests)} more requests: {counts(batch)}")
        print(f"    {twice} answers were there already: paid twice")
        print(f"    failed again: {', '.join(count_words([tries[-1].cause for tries in again.tries.values() if tries[-1].cause]))}")

    print("\nAFTER: find the cause, send again only what failed")
    show_failures(night, results, say)
    plan = night.next_batch()
    show_chunks(night, plan, say)
    parts = sum(bool(read_id(request["custom_id"])[2]) for request in plan.requests)
    say(f"[6] the retry batch: {len(plan.requests)} requests, not {len(requests)}")
    print(f"    {parts} chunks of long files, {len(plan.requests) - parts} as they were")
    print(f"    ended: {counts(retry(client, night, plan.requests))}")
    show_long_files(night, plan, say)
    say("[8] " + "\n".join(lines(report(night))))
    if LIVE:
        from ci.job import save_tests

        names = save_tests(night, sorted({read_id(request["custom_id"])[0] for request in plan.requests}))
        print(f"\nClaude's tests are in generated/: {', '.join(names) or 'none'}")
    else:
        print("\nA pretend API (demo/pretend_api.py) plays the numbers of\nthe case study. It shows what the code does with them.")


if __name__ == "__main__":
    main()
