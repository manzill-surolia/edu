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
        # Step 2: Read every result by its custom_id, never by its position.
        #   Why: results come in any order; custom_id is the one way back.
        #   - "ended" says each request is finished, not that it worked.
        #   - Keep the answer of a request that worked: nobody pays twice.
        came = []
        for entry in results:
            number, _, of = read_id(entry.custom_id)
            if number not in self.pulls:
                raise ValueError(f"this batch is not from here: nobody knows {entry.custom_id}")
            done = judge(entry.result, lambda: self.count(self.request(entry.custom_id)), self.window)
            self.tries.setdefault(entry.custom_id, []).append(done)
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
        # Step 7: Put the chunks of a pull request together again.
        #   Why: a pull request is done when all its chunks are good, not before.
        #   - Each chunk keeps its own file: two chunks can have a class of
        #     the same name, and in one file the second would replace the first.
        units = [custom_id(number)] if self.good(custom_id(number)) else self.units(number)
        files = {f"test_{unit.replace('-', '_')}.py": self.good(unit) for unit in units}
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

        # Step 4: Pick the fix from the cause of the failure.
        #   Why: the same request again helps only when nothing was wrong.
        #   - More max_tokens helps an answer that was cut off.
        #   - An input that is too long needs chunks instead.
        fix = FIX.get(last.cause, PERSON) if len(tries) < MAX_TRIES else PERSON
        if fix == CHUNKS:
            made = {} if of else self.in_chunks(self.pulls[number])
            return made, "" if made else f"{why}; " + ("it is a chunk already" if of else "no cut between two functions helps")
        if fix == PERSON:
            return {}, why if len(tries) < MAX_TRIES else f"{len(tries)} tries, the last one: {why}"
        return {unit: self.request(unit)}, ""

    def in_chunks(self, pull: Pull) -> dict[str, dict]:
        """The answer has to fit too. It shares the window with the input, and the tests are about as long as the code.
        So a chunk may have half of the window or half of max_tokens, whichever is less."""
        limit = min(self.window, ROOM) // 2

        def tokens(text: str, chunk: int = 0, of: int = 0) -> int:
            return self.count(request_for(pull, text, chunk, of)) or 0

        of = split(pull.source, lambda text, chunk, of: 0 < tokens(text, chunk, of) <= limit, tokens(pull.source) // limit)
        return {unit: self.request(unit) for unit in (custom_id(pull.number, chunk, of) for chunk in range(1, of + 1))}
