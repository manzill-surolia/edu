"""5B.06 · Disambiguation Patterns and Tool-Wrapper Discipline

Problem: A find_orders tool searches three shards, and its backend may find
orders, find none, be denied, time out, lose a shard, return None or crash. If
the tool hands back a bare None, [] or exception, the model can read "nothing"
two ways: a real none, or a search that never covered everything.

Solution: One decorator gives every tool the same envelope, so no result can be
read two ways. It always sets a status from a fixed set with a plain-language
meaning, echoes the query, says which scope was searched and which was missed,
gives a count, flags truncation and gives a retry hint. A bare None, [] or
exception never reaches the model. A self-test feeds the wrapper each failure
mode and checks that every result has one meaning only.

Flow:
  Wrapper:   start the envelope -> call the backend -> map outcome to one status -> add meaning, count, truncation
  Self-test: each fake backend -> wrap and run it -> check one meaning only -> print a table row ↺
  Example:   shard down -> print the full envelope

Run: python 5B.06.py (offline, standard library only).
"""

# Standard library: functools keeps the wrapped tool's name; json prints the envelope;
# Enum defines the fixed set of statuses.
import functools
import json
from enum import Enum

# The scope every search covers, and how many results go back to the model.
SHARDS = ("eu-1", "eu-2", "us-1")  # where customer orders live
LIMIT = 3  # results returned at most; the count still gives the true total


# THE STATUS SET: every outcome maps to exactly one of these.
class Status(str, Enum):
    OK = "ok"  # searched everything, found results
    EMPTY = "empty"  # searched everything, found nothing: a real "none"
    PARTIAL = "partial"  # some scope could not be searched: "none" is unproven
    ACCESS_DENIED = "access_denied"  # not allowed to search
    TIMEOUT = "timeout"  # the search didn't finish
    ERROR = "error"  # the tool itself failed


MEANING = {  # PLAIN-LANGUAGE MEANING: what the model may conclude from each status
    Status.OK: "Results found.",
    Status.EMPTY: "Every shard was searched. There are no matching records.",
    Status.PARTIAL: "Some shards could not be searched. Missing records may exist "
                    "there; do not say there are none.",  # unproven, not "none"
    Status.ACCESS_DENIED: "Not allowed to search. This says nothing about whether "
                          "records exist.",  # neither yes nor no
    Status.TIMEOUT: "The search did not finish. Retry later; do not say there are "
                    "none.",  # retry instead of concluding
    Status.ERROR: "The tool failed. This says nothing about whether records exist.",
}


# Raised by a backend that searched only some shards: it carries the rows it did
# find and the shards it missed.
class ShardsDown(Exception):
    # Keep the partial rows and the missing shards for the wrapper.
    def __init__(self, rows: list, missing: list[str]) -> None:
        super().__init__(f"shards down: {missing}")
        self.rows, self.missing = rows, missing


# The decorator every tool goes through. Whatever the backend does, the model gets
# the same envelope back.
def disciplined(fn):
    """TOOL-WRAPPER DISCIPLINE: one envelope, whatever the backend does."""
    # The wrapped tool: takes the query as keyword arguments, returns the envelope.
    @functools.wraps(fn)
    def wrapper(**query) -> dict:
        # Step 1: start the envelope with defaults: the query echoed, every shard searched.
        env = {"tool": fn.__name__, "query": query, "searched": list(SHARDS),
               "missing": [], "count": 0, "results": [], "truncated": False,
               "retry_after_s": None}  # the retry hint, set only for timeouts
        try:
            rows = fn(**query)  # Step 2: call the backend
            if rows is None:  # CONTRACT: a backend must never answer None
                raise TypeError("backend returned None")
            # Step 3: map the outcome to one status; any rows means OK, none means EMPTY.
            status = Status.OK if rows else Status.EMPTY
        except ShardsDown as e:
            # Some shards missed: keep what was found and name what wasn't searched.
            rows, status = e.rows, Status.PARTIAL
            env["searched"] = [s for s in SHARDS if s not in e.missing]
            env["missing"] = e.missing
        except PermissionError:  # nothing was searched
            rows, status, env["searched"] = [], Status.ACCESS_DENIED, []
        except TimeoutError:  # nothing finished; tell the model when to retry
            rows, status, env["searched"] = [], Status.TIMEOUT, []
            env["retry_after_s"] = 30
        except Exception as e:  # any other failure, a None answer included
            rows, status, env["searched"] = [], Status.ERROR, []
            env["error"] = repr(e)  # what went wrong, for debugging
        # Step 4: the meaning, the true count, at most LIMIT results, and truncation.
        env.update(status=status.value, meaning=MEANING[status], count=len(rows),
                   results=rows[:LIMIT], truncated=len(rows) > LIMIT)
        return env  # never a bare None, [] or exception
    return wrapper


# Builds a fake backend that always raises the given exception.
def raises(exc: Exception):
    def backend():  # the fake backend
        raise exc
    return backend


# One fake backend per behaviour the wrapper must handle.
BACKENDS = {
    "found": lambda: [{"order": f"A-{n}"} for n in range(1001, 1006)],  # 5: over LIMIT
    "none": lambda: [],  # a real "none"
    "denied": raises(PermissionError("403")),
    "timeout": raises(TimeoutError()),
    "shard_down": raises(ShardsDown([{"order": "A-2001"}], missing=["eu-2"])),  # eu-2 down
    "returns_none": lambda: None,  # breaks the contract
    "crash": lambda: 1 / 0,  # an unexpected exception
}


# Builds the find_orders tool on top of one fake backend, wrapped by the decorator.
def make_find_orders(backend):
    @disciplined
    def find_orders(customer_id: str) -> list:  # the raw tool just asks the backend
        return backend()
    return find_orders


# Step 7: the self-test. Each assert is a rule that keeps one meaning per result.
def check_unambiguous(env: dict) -> None:
    """The rules that make "nothing" mean one thing only."""
    status = Status(env["status"])  # fails if the status is outside the set
    assert env["query"], "the query is always echoed"
    assert env["meaning"] == MEANING[status]  # the meaning matches the status
    if status is Status.EMPTY:  # a real "none" needs every shard searched
        assert env["searched"] == list(SHARDS) and not env["missing"], \
            "EMPTY only when every shard was searched"
    if status is Status.PARTIAL:  # partial must say which shards were missed
        assert env["missing"], "PARTIAL names what was not searched"
    # Failures searched nothing and found nothing.
    if status in (Status.ACCESS_DENIED, Status.TIMEOUT, Status.ERROR):
        assert env["count"] == 0 and env["searched"] == []
    if env["truncated"]:  # truncated results still report the full count
        assert env["count"] > len(env["results"]), "truncation keeps the true count"


# Run the self-test over every backend, then show one envelope in full.
if __name__ == "__main__":
    # The table header.
    print(f"{'backend':<13}{'status':<14}{'count':>5}{'truncated':>10}  "
          f"{'searched':<16}missing")
    for name, backend in BACKENDS.items():  # Step 5: each fake backend
        env = make_find_orders(backend)(customer_id="C-2087")  # Step 6: wrap and run it
        check_unambiguous(env)  # Step 7: one meaning only, or an AssertionError
        # Step 8: one table row per backend.
        searched = ",".join(env["searched"]) or "-"
        missing = ",".join(env["missing"]) or "-"  # "-" when nothing is missing
        print(f"{name:<13}{env['status']:<14}{env['count']:>5}"
              f"{env['truncated']!s:>10}  {searched:<16}{missing}")
    print("\nPASS  every outcome maps to one status with one meaning")  # no assert failed
    # Step 9: the case that is easiest to misread, a shard that is down.
    print("\nWhat the model receives when a shard is down:")
    env = make_find_orders(BACKENDS["shard_down"])(customer_id="C-2087")
    print(json.dumps(env, indent=2))  # Step 10: the full envelope
