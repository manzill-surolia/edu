"""
Who waits decides: the Messages API now, or a batch at half price.

One day of insurance claims, each on the path its reader needs.
  - A claim a person waits for goes now; the backlog goes in a batch.
  - What fails is sent again with the fix for its cause.
  - Every claim that came in is counted at the end, so a lost one shows.

Run:
  python -m routing.day          scripted replies, no key needed
  python -m routing.day --live   real Claude: 3 calls and a real batch,
                                 which can take up to 24 hours
"""

from __future__ import annotations

from datetime import datetime

from backend import store
from claims.reader import Claim
from extraction.request import for_claim
from recovery.next_step import next_requests, read_result
from recovery.parts import join, split
from routing.costs import CLAIMS_A_DAY, SAME_DAY, plans
from routing.router import BATCH, NOW, UNTIL_READ, path_again, path_for
from sending.send import RealClock, check_ids, send_batch, send_now

SEND = {NOW: send_now, BATCH: send_batch}
MAX_ROUNDS = 3  # the first try, and two more for what failed

# The records a person made, by claim id: "CLM-4101" -> its record.
Labels = dict[str, dict]


def quiet(line: str) -> None:
    """The default log: say nothing."""


def finish(claim_id: str, records: list[dict], now: datetime, log=quiet) -> None:
    """All requests of a claim gave a record. Save the claim, or give it to a person when the record can't be trusted."""
    record, conflicts = join(records)
    if len(records) > 1:
        log(f"    {claim_id}: {len(records)} parts joined to one record")
    if conflicts:
        store.hand_over(claim_id, f"its parts disagree on {', '.join(conflicts)}")
    elif all(value is None for value in record.values()):
        store.hand_over(claim_id, "the document gives none of the values")
    else:
        store.save(claim_id, record, now)


def process(client, claims: list[Claim], path: str, clock, read_at: datetime, log=quiet) -> None:
    """These claims to the end: each one is saved, or a person has it."""
    by_id = {claim.claim_id: claim for claim in claims}
    waiting = {claim_id: for_claim(claim) for claim_id, claim in by_id.items()}  # custom_id -> its request
    owner = {claim_id: claim_id for claim_id in by_id}  # custom_id -> its claim. Looked up, never cut out of the id
    made_of = {claim_id: [claim_id] for claim_id in by_id}  # claim -> the custom_ids that make it up
    records: dict[str, dict] = {}
    last_cause: dict[str, str] = {}

    for tries in range(1, MAX_ROUNDS + 1):
        results, again = SEND[path](client, waiting, clock, log), {}
        for custom_id, params in waiting.items():  # what was sent, not what came back: so no claim gets lost
            store.bill(path, results.get(custom_id))
            outcome = read_result(results.get(custom_id))
            if outcome.record:
                records[custom_id] = outcome.record
                continue
            claim = by_id[owner[custom_id]]
            last_cause[claim.claim_id] = outcome.why
            action, instead = next_requests(custom_id, params, outcome, claim)
            log(f"[6] {custom_id}: {outcome.why} -> {action}" + (f"\n      ({outcome.detail[:80]})" if outcome.detail else ""))
            if not instead:
                store.hand_over(claim.claim_id, ": ".join(filter(None, (outcome.why, outcome.detail))))
            elif custom_id not in instead:
                log(f"[7]   {len(claim.text):,} characters, cut into {', '.join(i.removeprefix(custom_id) for i in instead)}")
                made_of[claim.claim_id] = list(instead)
            owner |= dict.fromkeys(instead, claim.claim_id)
            again |= instead

        for claim_id, ids in made_of.items():
            if claim_id not in store.SAVED and claim_id not in store.WITH_PERSON and all(i in records for i in ids):
                finish(claim_id, [records[i] for i in ids], clock.now(), log)
        waiting = {i: params for i, params in again.items() if owner[i] not in store.WITH_PERSON}
        if not waiting:
            return
        if tries < MAX_ROUNDS:
            path = path_again(path, clock.now(), read_at)
            hours = (read_at - clock.now()).total_seconds() / 3600
            log(f"[8] {len(waiting)} requests go again, {hours:.1f} h before the report is read\n      -> {path}")
    for custom_id in waiting:
        claim_id = owner[custom_id]
        store.hand_over(claim_id, f"no record after {MAX_ROUNDS} tries, the last cause: {last_cause[claim_id]}")


def run_day(client, claims: list[Claim], clock, choose=path_for, log=quiet) -> None:
    """The morning's claims, each on the path that `choose` picks. The result is in backend/store.py."""
    check_ids([claim.claim_id for claim in claims])
    store.reset()
    read_at = clock.now() + UNTIL_READ
    for claim in (c for c in claims if choose(c) == NOW):  # first, and one at a time: each is saved as soon as it is back
        process(client, [claim], NOW, clock, read_at, log)
    if batch := [c for c in claims if choose(c) == BATCH]:
        process(client, batch, BATCH, clock, read_at, log)


#   Good practice: count outcomes from the list of inputs you sent, not from the results that came back, so a lost or mismatched result shows up.

#   Bad practice: counting only the results that came back: a request with no result leaves no trace, and the report says everything worked.

# show_result(): counts what happened to every claim that was sent, from the list of claims, and prints it.
#   def show_result(...)  makes a function with this name; main()
#                         calls it at the end of the day
#   claims: list[Claim]   input: the 9 claims that came in, in order
#   labels: Labels        input: claim id -> the record a person made
#                         of it, from claims/labels.json
#   log=quiet             where the [9] line goes; quiet writes it
#                         nowhere
#   -> None               returns nothing: it prints the result
def show_result(claims: list[Claim], labels: Labels, log=quiet) -> None:
    # Step 9:

    # We start from the ids of the claims we sent, not from the results (the brackets are a short for loop).
    #   claim.claim_id for claim in claims  each claim's id: "CLM-4101" ...
    ids = [claim.claim_id for claim in claims]

    # lost will hold the ids of the claims that got lost on the way; it starts empty.
    lost = []

    # We go through the ids of the claims we sent, in their order.
    for claim_id in ids:
        # The mistake this catches: a claim that is neither in store.SAVED nor in store.WITH_PERSON left no trace, so we add it to lost.
        if claim_id not in store.SAVED and claim_id not in store.WITH_PERSON:
            lost.append(claim_id)

    # matches will hold, for each saved record, True when it equals the person's record; it starts empty.
    matches = []

    # We go through the ids of the saved claims in store.SAVED.
    for claim_id in store.SAVED:
        # We add True when the saved record equals labels[claim_id], the record a person made; False means a result went to the wrong claim.
        matches.append(store.SAVED[claim_id] == labels[claim_id])

    # We count the True values with sum() (each counts as 1): the records that are right.
    right = sum(matches)

    # We log how many claims were sent, saved, with a person, and lost: "[9] 9 claims: 8 saved, 1 with a person, 0 lost".
    #   len(ids)                every claim that was sent: 9
    #   len(store.SAVED)        the claims with a record
    #   len(store.WITH_PERSON)  the claims a person has
    #   len(lost)               the claims with neither: 0 when none is lost
    log(f"[9] {len(ids)} claims: {len(store.SAVED)} saved, {len(store.WITH_PERSON)} with a person, {len(lost)} lost")

    # We print how many saved records match what a person read: "8 of 8".
    print(f"    saved as a person read them: {right} of {len(store.SAVED)}")

    # We go through the claims a person has, each with why it is there.
    for claim_id, why in store.WITH_PERSON.items():
        # We print its id and, on the next line, why: "invalid_request_error: image/tiff is not supported".
        print(f"    {claim_id} is with a person:\n      {why}")

    # We print how many requests were paid at full price (NOW) and at half price (BATCH), from store.BILLED.
    print(f"    paid: {store.BILLED[NOW]} requests at full price, {store.BILLED[BATCH]} at half price")


def show_before(claims: list[Claim], pretend) -> None:
    """The two plans with one path for every claim: the same code and claims, on the pretend API."""
    waited_for = [c.claim_id for c in claims if c.group == "same-day"]
    print("BEFORE: one path for every claim")
    client, clock = pretend()
    run_day(client, claims, clock, choose=lambda claim: NOW)
    longest = max(len(split(claim.text)) for claim in claims)
    print(f"  all now: {store.BILLED[NOW]} requests at full price (the long file\n"
          f"      takes {longest}), but nobody reads {len(claims) - len(waited_for)} of the {len(claims)}\n      claims before tomorrow")
    client, clock = pretend()
    start = clock.now()
    run_day(client, claims, clock, choose=lambda claim: BATCH)
    minutes = (max(store.READY[i] for i in waited_for) - start).total_seconds() / 60
    print(f"  all in one batch: {len(waited_for)} reviewers wait {minutes:.0f} minutes\n"
          "      this time, and it may take 24 hours\n\nAFTER: who waits decides the path")


def main() -> None:
    from claims.reader import read_inbox, read_labels
    from claude_env import LIVE, get_client
    from demo.pretend_api import FAULTS, pretend
    from explain import explained

    say = explained({
        1: "Does a person wait for this claim? Then it goes now. If nobody waits, it can go into a batch.",
        2: "A batch costs half. The last column says what that means for a reviewer who waits.",
        3: "The Messages API: full price, but the answer is back in seconds.",
        4: "One request for each claim. The batch has ended when every request is finished, within 24 hours.",
        5: "Results come in any order, so custom_id ties each one to its claim. succeeded: Claude answered.",
        6: "The cause decides what changes. The same request again helps only when nothing was wrong with it.",
        7: "Too long for one request: cut between paragraphs. Every part gets a custom_id of its own.",
        8: "What worked is not paid for twice. A second batch needs 24 hours again, so look at the deadline.",
        9: "Counted from the claims that came in, so a lost one would show. Then compared with a person's records.",
    })
    claims = read_inbox()
    if LIVE:
        client, clock = get_client([]), RealClock()
    else:
        show_before(claims, pretend)
        client, clock = pretend(FAULTS)

    for group in dict.fromkeys(claim.group for claim in claims):
        those = [claim for claim in claims if claim.group == group]
        say(f"[1] {len(those)} {group} claims -> {path_for(those[0])}")
    say(f"[2] {CLAIMS_A_DAY:,} claims a day, {SAME_DAY:,} of them same-day")
    for name, dollars, ready in plans():
        print(f"    {name:<20}${dollars:>6.2f}   same-day: {ready}")
    print()
    run_day(client, claims, clock, log=say)
    print()
    show_result(claims, read_labels(), log=say)
    if not LIVE:
        print("\nThe replies and the clock are scripted. Add --live to\nsee what Claude does.")


if __name__ == "__main__":
    main()
