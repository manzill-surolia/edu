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

# The requests of a retry by their custom_id: "pr-1064-chunk-2of3" -> its request.
RequestsById = dict[str, dict]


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

    # read(): takes the results of one batch in, by custom_id, and keeps every try.
    #   def read(...)  makes a method with this name; main() and retry()
    #                  in recovery/run.py call it
    #   self           the Night: its pull requests and the tries so far
    #   results        input: the batch's results, one entry each, in any
    #                  order: entry.custom_id and entry.result
    #   -> list[str]   returns their custom_ids in the order they came:
    #                  ["pr-1003", "pr-1103", ...]
    def read(self, results) -> list[str]:
        # Step 2:

        # We start came as an empty list: the custom_ids, in the order the results come.
        came = []

        # We go through the batch's results one entry at a time.
        for entry in results:
            # We call read_id() on the custom_id: "pr-1064-chunk-2of3" gives (1064, 2, 3); the chunk is not needed here, so _.
            #   number, _, of  fills three names from the three numbers
            number, _, of = read_id(entry.custom_id)

            # If no pull request of tonight has this number, the results are from another batch: we raise a ValueError rather than mix them.
            if number not in self.pulls:
                raise ValueError(f"this batch is not from here: nobody knows {entry.custom_id}")

            # We call judge() to find what became of the request; the lambda counts the tokens of the rebuilt request, and only when judge() needs it.
            #   entry.result       what the batch says of this request
            #   lambda: ...        a small function with no inputs;
            #                      its code runs only when called
            #   self.request(...)  builds the request again from its id
            #   self.count(...)    counts its input tokens
            #   self.window        the context window: 4000 tokens
            done = judge(entry.result, lambda: self.count(self.request(entry.custom_id)), self.window)

            # We get the list of this request's tries from self.tries; setdefault() puts an empty list there the first time.
            #   .setdefault(key, [])  the list under the key; a new empty
            #                         one, kept there, when there is none
            kept = self.tries.setdefault(entry.custom_id, [])

            # We append this try to that list, so a good answer is never lost and the tries are counted, batch after batch.
            kept.append(done)

            # If this is a chunk's result (of is not 0), we keep in self.cut into how many chunks its pull request was cut.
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

    # tests(): gives the test files of a pull request, or {} while one of its parts has no good answer.
    #   def tests(...)     makes a method with this name; untested(),
    #                      next_batch(), report() and run.py call it
    #   self               the Night: its pull requests and the tries so far
    #   number: int        input: the pull request's number, 1064
    #   -> dict[str, str]  returns {file name: test file}:
    #                      {"test_pr_1064_chunk_1of3.py": "import ...", ...}
    def tests(self, number: int) -> dict[str, str]:
        # Step 7:

        # If the whole file already has a good answer, self.good() gives it, and that one request is enough.
        #   custom_id(number)  the whole file's custom_id: "pr-1064"
        #   self.good(...)     its first good test file, or "" when none
        if self.good(custom_id(number)):
            # We take only the whole file's custom_id, in a list of one.
            units = [custom_id(number)]
        else:
            # If not, we take every request the pull request is made of now, with self.units(number): one per chunk.
            units = self.units(number)

        # We start files as an empty dict: a file name leads to its test file.
        files = {}

        # We go through the requests one by one.
        for unit in units:
            # We name each test file after its custom_id, with _ for -: two chunks can have a class of the same name, and in one file the second would replace the first.
            #   unit.replace("-", "_")  "pr-1064-chunk-1of3" becomes
            #                           "pr_1064_chunk_1of3"
            #   f"test_{...}.py"        "test_pr_1064_chunk_1of3.py"
            file_name = f"test_{unit.replace('-', '_')}.py"

            # We put the request's good answer, self.good(unit), under that name; "" when it has none.
            files[file_name] = self.good(unit)

        # The decision: all() is True only when every file has a good answer; if one has none, the pull request has no tests yet, so we return {}.
        if not all(files.values()):
            return {}

        # Every part has a good answer: we return the test files.
        return files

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

    # fix(): picks what goes out again for one request that failed, from the cause of its last try.
    #   def fix(...)   makes a method with this name; next_batch()
    #                  calls it for each request with no good answer
    #   self           the Night: its pull requests and the tries
    #   unit: str      input: the request's custom_id, "pr-1064"
    #   -> tuple[...]  returns two things: the requests to send and
    #                  "", or {} and why a person has to look
    #   RequestsById   the requests by custom_id:
    #                  {"pr-1064-chunk-1of3": {...}, ...}
    #   str            the reason, "" when there is none
    def fix(self, unit: str) -> tuple[RequestsById, str]:
        # We call read_id(): it gives the pull request's number and the number of chunks, of (0 for a whole file); the chunk number is not needed, so _.
        number, _, of = read_id(unit)

        # We take every try of this request so far, or an empty list when there is none (get() with a default []).
        tries = self.tries.get(unit, [])

        # If the request has no try, there is no result to read: we send nothing and ask whether all the night's batches were given.
        if not tries:
            return {}, f"{unit} has no result: did you give all the batches of this night?"

        # We take the last try ([-1]): it is the one that counts.
        last = tries[-1]

        # We join the cause and the detail with ": " into why; filter(None, ...) leaves out one that is empty.
        #   (last.cause, last.detail)  ("too long", "4,496 tokens, ...")
        #   filter(None, ...)          keeps only the texts that aren't ""
        #   ": ".join(...)             "too long: 4,496 tokens, ..."
        why = ": ".join(filter(None, (last.cause, last.detail)))

        #   Good practice: Pick each retry's fix from its cause: the same request after a server error, more max_tokens for a cut-off answer, chunks for a too-long input.

        #   Bad practice: Retrying every failure the same way, or raising max_tokens for a too-long input: max_tokens caps only the answer, so the input still doesn't fit.

        # Step 4:

        # If the request has had fewer than MAX_TRIES (3) tries, we look up the fix for its last cause.
        if len(tries) < MAX_TRIES:
            # FIX.get() gives the fix for the cause, or PERSON for a cause that FIX doesn't list.
            fix = FIX.get(last.cause, PERSON)
        else:
            # If not, it has had its 3 tries: whatever the cause, a person looks (PERSON).
            fix = PERSON

        # If the fix is CHUNKS, the input is too long: the file has to be cut into chunks.
        if fix == CHUNKS:
            # If this request is a chunk already (of is not 0), it can't be cut again, so there are no requests.
            if of:
                made = {}
            else:
                # If not, in_chunks() cuts the pull request's file into chunks and gives a request for each.
                made = self.in_chunks(self.pulls[number])

            # If there are chunks to send, we return their requests and "": nothing for a person.
            if made:
                return made, ""

            # If this request is a chunk already, that is the reason a person has to look.
            if of:
                reason = "it is a chunk already"
            else:
                # If not, no cut of the file made every chunk fit.
                reason = "no cut between two functions helps"

            # We return no requests, and why with the reason after it: "too long: ...; it is a chunk already".
            return made, f"{why}; " + reason

        # If the fix is PERSON, we send no requests, only the reason, which next_batch() puts on the list for a person.
        if fix == PERSON:
            # If the request had fewer than MAX_TRIES tries, the reason is why the last one failed.
            if len(tries) < MAX_TRIES:
                return {}, why

            # After MAX_TRIES, the reason also says how many tries there were: "3 tries, the last one: cut off".
            return {}, f"{len(tries)} tries, the last one: {why}"

        # Any other fix sends the same request again, built anew by self.request(unit): after a cut-off answer it gets twice the room in max_tokens.
        return {unit: self.request(unit)}, ""

    def in_chunks(self, pull: Pull) -> dict[str, dict]:
        """The answer has to fit too. It shares the window with the input, and the tests are about as long as the code.
        So a chunk may have half of the window or half of max_tokens, whichever is less."""
        limit = min(self.window, ROOM) // 2

        def tokens(text: str, chunk: int = 0, of: int = 0) -> int:
            return self.count(request_for(pull, text, chunk, of)) or 0

        of = split(pull.source, lambda text, chunk, of: 0 < tokens(text, chunk, of) <= limit, tokens(pull.source) // limit)
        return {unit: self.request(unit) for unit in (custom_id(pull.number, chunk, of) for chunk in range(1, of + 1))}
