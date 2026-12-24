"""
One night: what came back from its batches, what goes out again.

  night.read(results)  the results of one batch: the first, a retry,
                       or both one after the other
  night.next_batch()   the requests worth sending, and the pull
                       requests that need a person
  night.tests(number)  the test files of a pull request, once all of
                       it is there
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass, field

from pull_requests.backlog import Pull
from recovery.causes import CHUNKS, CUT_OFF, FIX, PERSON, Try, judge
from recovery.chunks import chunks, split, take_apart
from recovery.request import ROOM, custom_id, read_id, request_for

MAX_TRIES = 3  # after that, a person looks


@dataclass
class Plan:
    requests: list[dict] = field(default_factory=list)  # for the next batch
    person: dict[int, str] = field(default_factory=dict)  # pull request: why another try won't help


class Night:
    def __init__(self, pulls: list[Pull], window: int, count: Callable[[dict], int | None]):
        self.pulls = {pull.number: pull for pull in pulls}
        self.window, self.count = window, count
        self.tries: dict[str, list[Try]] = {}  # custom_id: what became of it, batch after batch
        self.cut: dict[int, int] = {}  # pull request: the number of its chunks

    def request(self, unit: str) -> dict:
        """Build a request again from its custom_id. After a cut-off answer it gets twice the room."""
        number, chunk, of = read_id(unit)
        pull = self.pulls[number]
        source = chunks(pull.source, of)[chunk - 1].text if of else pull.source
        cut_off = sum(done.cause == CUT_OFF for done in self.tries.get(unit, []))
        return request_for(pull, source, chunk, of, room=ROOM * 2 ** cut_off)

    #   Good practice: Match every batch result to its request by custom_id, never by position, and keep each good answer so you never pay for it twice.

    #   Bad practice: Reading the tenth result as the tenth pull request gives answers to the wrong files, since batch results return in any order.

    # We define read(): it takes the results of one batch in and returns their custom_ids in the order they came (-> list[str]).
    def read(self, results) -> list[str]:
        # Step 2:

        # came starts as an empty list of the custom_ids, in the order the results come.
        came = []

        # We go through the batch's results one entry at a time.
        for entry in results:
            # read_id(custom_id) gives the pull request, the chunk and the number of chunks: "pr-1064-chunk-2of3" is (1064, 2, 3); the chunk is not needed here, so _.
            number, _, of = read_id(entry.custom_id)

            # A custom_id that no pull request of tonight has means results of another batch: we raise a ValueError rather than mix them.
            if number not in self.pulls:
                raise ValueError(f"this batch is not from here: nobody knows {entry.custom_id}")

            # judge(result, tokens, window) finds what became of it; the lambda counts the tokens of the rebuilt request only when judge needs it.
            done = judge(entry.result, lambda: self.count(self.request(entry.custom_id)), self.window)

            # Every try is kept under its custom_id, batch after batch (setdefault() makes the list the first time), so a good answer is never lost and the tries are counted.
            self.tries.setdefault(entry.custom_id, []).append(done)

            # A chunk's result (of is not 0) says into how many chunks its pull request was cut, and we keep that in self.cut.
            if of:
                self.cut[number] = of

            # We append the custom_id to came.
            came.append(entry.custom_id)

        # We return the custom_ids in the order they came.
        return came

    def units(self, number: int) -> list[str]:
        """The requests that make up a pull request now: one for the file, or one for each chunk of it."""
        of = self.cut.get(number, 0)
        return [custom_id(number, chunk, of) for chunk in range(1, of + 1)] if of else [custom_id(number)]

    def good(self, unit: str) -> str:
        return next((done.code for done in self.tries.get(unit, []) if done.code), "")

    #   Good practice: Count a split item done only when every chunk has a whole answer: "succeeded" only means the request ran, and its answer may be cut off at max_tokens.

    #   Bad practice: Counting a chunked pull request done when one chunk's answer was cut off leaves a hole in its tests that nobody sees.

    # We define tests(): it gives the test files of a pull request, {file name: test file}, or {} while something is missing (-> dict[str, str]).
    def tests(self, number: int) -> dict[str, str]:
        # Step 7:

        # If the whole file already has a good answer (self.good()), that one request is enough; else we take every request it is made of now, self.units(number).
        units = [custom_id(number)] if self.good(custom_id(number)) else self.units(number)

        # Each chunk keeps its own file, named after its custom_id with _ for - : two chunks can have a class of the same name, and in one file the second would replace the first.
        files = {f"test_{unit.replace('-', '_')}.py": self.good(unit) for unit in units}

        # all() is True only when every file has a good answer; one chunk without one, and the pull request has no tests yet, so we return {}.
        return files if all(files.values()) else {}

    def untested(self, number: int) -> list[str]:
        """The public functions of the file that none of its tests calls. Claude can leave one out."""
        try:
            public = take_apart(self.pulls[number].source)[1]
        except (SyntaxError, ValueError):
            return []  # not Python: nobody knows its functions
        trees = [ast.parse(code) for code in self.tests(number).values()]
        called = {getattr(node, "id", getattr(node, "attr", "")) for tree in trees for node in ast.walk(tree)}
        return [name for name, _ in public if name not in called]

    def numbers(self) -> list[int]:
        """The pull requests of this night: every one that has a result."""
        return sorted({read_id(unit)[0] for unit in self.tries})

    def next_batch(self) -> Plan:
        """What to send now. While one chunk needs a person, the other chunks of its pull request wait too."""
        plan = Plan()
        for number in (number for number in self.numbers() if not self.tests(number)):
            requests = {}
            for unit in (unit for unit in self.units(number) if not self.good(unit)):
                again, why = self.fix(unit)
                requests |= again
                if not again:
                    plan.person[number] = why
            if number not in plan.person:
                plan.requests += [{"custom_id": unit, "params": params} for unit, params in requests.items()]
        return plan

    # We define fix(): it gives what goes out again for one request, ({custom_id: request}, ""), or ({}, why a person has to look) (-> tuple).
    def fix(self, unit: str) -> tuple[dict[str, dict], str]:
        # read_id() gives the pull request's number and whether this is a chunk (of is not 0); the chunk number is not needed, so _.
        number, _, of = read_id(unit)

        # tries is every try of this request so far, or an empty list (get() with a default []).
        tries = self.tries.get(unit, [])

        # A request with no try has no result to read: we send nothing and ask whether all the night's batches were given.
        if not tries:
            return {}, f"{unit} has no result: did you give all the batches of this night?"

        # The last try ([-1]) is the one that counts.
        last = tries[-1]

        # why joins the cause and the detail with ": " (filter(None, ...) leaves out an empty one).
        why = ": ".join(filter(None, (last.cause, last.detail)))

        #   Good practice: Pick each retry's fix from its cause: the same request after a server error, more max_tokens for a cut-off answer, chunks for a too-long input.

        #   Bad practice: Retrying every failure the same way, or raising max_tokens for a too-long input: max_tokens caps only the answer, so the input still doesn't fit.

        # Step 4:

        # FIX.get() gives the fix for the last cause, or PERSON for a cause it doesn't list; after MAX_TRIES (3) tries it is PERSON anyway.
        fix = FIX.get(last.cause, PERSON) if len(tries) < MAX_TRIES else PERSON

        # Too long: the file has to be cut into chunks.
        if fix == CHUNKS:
            # in_chunks(pull) cuts the file into requests; a chunk that is still too long (of is not 0) can't be cut again, so it gets {}.
            made = {} if of else self.in_chunks(self.pulls[number])

            # We return the chunks' requests and "", or, with none, nothing and why: it is a chunk already, or no cut helps, so a person looks.
            return made, "" if made else f"{why}; " + ("it is a chunk already" if of else "no cut between two functions helps")

        # No requests, only the reason, which next_batch() puts on the list for a person; after MAX_TRIES it also says how many tries there were.
        if fix == PERSON:
            return {}, why if len(tries) < MAX_TRIES else f"{len(tries)} tries, the last one: {why}"

        # The same request, built again by request(unit): after a cut-off answer it gets twice the room in max_tokens.
        return {unit: self.request(unit)}, ""

    def in_chunks(self, pull: Pull) -> dict[str, dict]:
        """The answer has to fit too. It shares the window with the input, and the tests are about as long as the code.
        So a chunk may have half of the window or half of max_tokens, whichever is less."""
        limit = min(self.window, ROOM) // 2

        def tokens(text: str, chunk: int = 0, of: int = 0) -> int:
            return self.count(request_for(pull, text, chunk, of)) or 0

        of = split(pull.source, lambda text, chunk, of: 0 < tokens(text, chunk, of) <= limit, tokens(pull.source) // limit)
        return {unit: self.request(unit) for unit in (custom_id(pull.number, chunk, of) for chunk in range(1, of + 1))}
