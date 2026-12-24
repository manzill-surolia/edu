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

    def read(self, results) -> list[str]:
        """Take the results of one batch in. Returns their custom_ids in the order they came."""
        # Step 2: Analyze Results: read every result by its custom_id, never by its position.
        #
        #   "ended" says that every request of the batch is finished, not that it worked: in the pretend run 180 succeeded and 20 errored. The results come in any order, pr-1003 first and then pr-1103, so the tenth result is not the tenth pull request. Its custom_id is the one way back, and an answer that worked is kept, so nobody pays for it twice.
        #
        #   Good practice: Match every batch result to its request by custom_id, never by position, and keep each good answer so you never pay for it twice.
        #   Bad practice: Reading the tenth result as the tenth pull request gives answers to the wrong files, since batch results return in any order.
        #
        #   So each result is matched to its pull request by its custom_id, judged, and added to what became of that request, in read(results).
        came = []
        for entry in results:
            # read_id(custom_id) gives the pull request, the chunk and the number of chunks: "pr-1064-chunk-2of3" is (1064, 2, 3).
            number, _, of = read_id(entry.custom_id)
            # A custom_id that no pull request of tonight has means results of another batch: stop rather than mix them.
            if number not in self.pulls:
                raise ValueError(f"this batch is not from here: nobody knows {entry.custom_id}")
            # judge(result, tokens, window) finds what became of it; the lambda counts the tokens only when judge needs it.
            done = judge(entry.result, lambda: self.count(self.request(entry.custom_id)), self.window)
            # Every try is kept, batch after batch, so a good answer is never lost and the number of tries is known.
            self.tries.setdefault(entry.custom_id, []).append(done)
            # A chunk's result says into how many chunks its pull request was cut.
            if of:
                self.cut[number] = of
            came.append(entry.custom_id)
        return came

    def units(self, number: int) -> list[str]:
        """The requests that make up a pull request now: one for the file, or one for each chunk of it."""
        of = self.cut.get(number, 0)
        return [custom_id(number, chunk, of) for chunk in range(1, of + 1)] if of else [custom_id(number)]

    def good(self, unit: str) -> str:
        return next((done.code for done in self.tries.get(unit, []) if done.code), "")

    def tests(self, number: int) -> dict[str, str]:
        """{file name: test file}, or {} while something is missing."""
        # Step 7: Merge Original + Retry Results: put the chunks of a pull request together again.
        #
        #   "succeeded" only says that a request ran: in the pretend run pr-1104-chunk-2of3 succeeded, but its answer was cut off, so that pull request has two good chunks and one hole. A pull request in chunks is done when all its chunks are good, not before. And for each request the rule is: if the original succeeded, use it; if original failed + retry succeeded, use retry.
        #
        #   Good practice: Count a split item done only when every chunk has a whole answer: "succeeded" only means the request ran, and its answer may be cut off at max_tokens.
        #   Bad practice: Counting a chunked pull request done when one chunk's answer was cut off leaves a hole in its tests that nobody sees.
        #
        #   So the test files of a pull request are its whole-file answer, or one good file per chunk, or nothing while a chunk is missing, in tests(number).
        # good(unit) is the first good answer of that request; if the whole file had one, that is the pull request's test.
        units = [custom_id(number)] if self.good(custom_id(number)) else self.units(number)
        # Each chunk keeps its own file: two chunks can have a class of the same name, and in one file the second would replace the first.
        files = {f"test_{unit.replace('-', '_')}.py": self.good(unit) for unit in units}
        # One chunk without a good answer, and the pull request has no tests yet.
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

    def fix(self, unit: str) -> tuple[dict[str, dict], str]:
        """({custom_id: request}, ""), or ({}, why a person has to look)."""
        number, _, of = read_id(unit)
        tries = self.tries.get(unit, [])
        if not tries:
            return {}, f"{unit} has no result: did you give all the batches of this night?"
        last = tries[-1]
        why = ": ".join(filter(None, (last.cause, last.detail)))

        # Step 4: Resubmit failures with appropriate modifications: pick the fix from the cause of each failure.
        #
        #   The same request again helps only when nothing was wrong with it, after a server error or an expired request. More max_tokens helps an answer that was cut off, but not an input that is too long: max_tokens caps the answer, so that file needs chunks. And a request with a mistake fails every time, so it is marked "manual review needed" for a person.
        #
        #   Good practice: Pick each retry's fix from its cause: the same request after a server error, more max_tokens for a cut-off answer, chunks for a too-long input.
        #   Bad practice: Retrying every failure the same way, or raising max_tokens for a too-long input: max_tokens caps only the answer, so the input still doesn't fit.
        #
        #   So FIX maps each cause to its fix, and every failed request gets new requests or a reason for a person, in fix(unit).
        # FIX[cause] names the fix; an unknown cause, or MAX_TRIES (3) tries already, goes to a person.
        fix = FIX.get(last.cause, PERSON) if len(tries) < MAX_TRIES else PERSON
        # Too long: in_chunks(pull) cuts the file. A chunk that is still too long can't be cut again, and a file no cut helps goes to a person.
        if fix == CHUNKS:
            made = {} if of else self.in_chunks(self.pulls[number])
            return made, "" if made else f"{why}; " + ("it is a chunk already" if of else "no cut between two functions helps")
        # No requests, only the reason, which next_batch() puts on the list for a person.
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
