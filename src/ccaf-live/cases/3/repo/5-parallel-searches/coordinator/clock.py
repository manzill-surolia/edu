"""
The clock: how long a reply takes when its subagents start together.

PretendClock, for the scripted run:
  - a browser has no threads, so the subagents run one by one;
  - the clock counts as if they had started together;
  - the seconds are written in backend/library.py, not measured.
  - The coordinator's own time for a reply is left out.
RealClock, for --live: threads run side by side, seconds are measured.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Row:
    """One subagent on the time line."""
    name: str
    start: float  # seconds since the run began
    seconds: float

    @property
    def end(self) -> float:
        return self.start + self.seconds


def minutes(seconds: float) -> str:
    return f"{round(seconds) // 60}:{round(seconds) % 60:02d}"


class PretendClock:
    seconds_per_mark = 15  # one "=" in the chart

    def __init__(self) -> None:
        self.now = 0.0
        self.rows: list[Row] = []

    #   Good practice: run the tool calls of one reply concurrently in your loop, so the total time is the slowest subagent, not the sum of all of them.

    #   Bad practice: running a reply's calls one after another in your own loop: the model asked for them together, yet the time adds up as if it had sent one per turn.

    # together(): runs the subagents of ONE reply, as if they started together.
    #   def together(...)  makes a method with this name; Research.start()
    #                      in research.py calls it for each reply
    #   self               the PretendClock it works on
    #   jobs: list[tuple]  input: one (name, function) per subagent:
    #                      ("devices", work), ("liability", work), ...
    #   -> list            returns each function's Result, in jobs' order
    def together(self, jobs: list[tuple]) -> list:
        # Step 4:

        # We call each job's function, one by one: the browser has no threads (the brackets are a short for loop).
        #   for _, work in jobs  each job's two parts: _ the name, unused
        #   work()               runs the subagent, gives back its Result
        #   [...]                a list of the Results, in the jobs' order
        results = [work() for _, work in jobs]

        # Every Row starts at self.now, the moment that the reply's subagents start together, and lasts its result's seconds (zip pairs each job with its result).
        #   zip(jobs, results)        pairs each job with its Result
        #   (name, _), result         the job's name, and its Result
        #   Row(name, self.now, ...)  one line of the chart: "devices"
        #   result.seconds            how long it took: 120 for 2:00
        rows = [Row(name, self.now, result.seconds) for (name, _), result in zip(jobs, results)]

        # The clock moves on by the slowest only (max, 0 for no rows); with one search per reply this same line adds them all up.
        #   (row.seconds for row in rows)  each subagent's seconds
        #   max(..., default=0)            the biggest: 150 for 2:30;
        #                                  0 when rows is empty
        #   +=                             adds it to self.now
        self.now += max((row.seconds for row in rows), default=0)

        # The new rows join the time line in self.rows, for the chart (+= adds them at the end).
        self.rows += rows

        # We return the results, in the order of the jobs.
        return results

    def elapsed(self) -> float:
        """Seconds since the run began."""
        return self.now

    def bar(self, row: Row) -> str:
        """One line of the chart: name, how long it took, and when."""
        before, long = (round(s / self.seconds_per_mark) for s in (row.start, row.seconds))
        return f"{row.name:<14}{minutes(row.seconds):>5} {' ' * before}{'=' * max(long, 1)}"


class RealClock(PretendClock):
    seconds_per_mark = 5

    def __init__(self) -> None:
        super().__init__()
        self.began = self.read()

    @staticmethod
    def read() -> float:
        import time  # only here: the scripted run must print the same every time

        return time.monotonic()

    def elapsed(self) -> float:
        return self.read() - self.began  # with the coordinator's own replies

    def together(self, jobs: list[tuple]) -> list:
        from concurrent.futures import ThreadPoolExecutor

        def measured(job: tuple) -> tuple:
            start = self.read()
            result = job[1]()
            return result, Row(job[0], start - self.began, self.read() - start)

        with ThreadPoolExecutor(max_workers=8) as pool:  # 7 names at most: 4 areas and 3 regions
            done = list(pool.map(measured, jobs))
        self.rows += [row for _, row in done]
        self.now = self.elapsed()
        return [result for result, _ in done]
