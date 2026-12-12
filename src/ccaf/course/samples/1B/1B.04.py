"""1B.04 · Parallel Execution — Fan-Out, Fan-In, and Synchronization

Problem: Three independent research questions (pricing, regulation, competitors)
asked one after another take as long as all three calls added up. Run them at
once carelessly and new problems appear: subtasks that need each other's output
run too early, one slow call holds everything up, one failure cancels the rest,
and the synthesis may run on too little material to be worth it.

Solution: Three research calls run at once on AsyncAnthropic. An independence test
runs before the fan-out and each call has its own timeout. The fan-in
(asyncio.gather, the synchronization barrier) keeps the successes, records the
failures and goes on to the synthesis only with a quorum. The demo prints latency
gain and cost: parallel saves wall-clock time, not tokens.

Flow:
  Fan-out: independence test -> start every call at once -> each under its own timeout
  Fan-in:  barrier waits for all -> keep successes, record failures -> quorum met?
  Finish:  synthesize the brief -> report latency and cost

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: asyncio runs the calls at once; time measures the latency gain.
import asyncio
import time

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# AsyncAnthropic: its calls can be awaited together instead of one by one.
MODEL = "claude-opus-5-5"
client = anthropic.AsyncAnthropic()  # reads ANTHROPIC_API_KEY from the environment
TIMEOUT_S = 120  # per call; one slow branch must not hold the barrier forever
QUORUM = 2  # successes needed before the synthesis is worth running

# Three research questions. Empty "needs": none waits for another's output.
SUBTASKS = [
    {"id": "pricing", "needs": [],  # needs no other subtask
     "prompt": "In about 100 words: how are e-bikes priced in Germany?"},
    {"id": "regulation", "needs": [],  # independent too
     "prompt": "In about 100 words: which rules apply to e-bikes sold in Germany?"},
    {"id": "competitors", "needs": [],  # and so is this one
     "prompt": "In about 100 words: who are the leading e-bike brands in Germany?"},
]


# Runs before the fan-out: parallel only makes sense if no subtask waits on another.
def independent(subtasks: list[dict]) -> bool:
    """INDEPENDENCE TEST: no subtask needs another's output, so order can't matter."""
    ids = {s["id"] for s in subtasks}  # every subtask in this batch
    return not any(ids & set(s["needs"]) for s in subtasks)  # nobody needs a sibling


# One awaited call: returns its text, how long it took on its own, and its tokens.
async def call(prompt: str) -> tuple[str, float, int]:
    """One model call. Returns its text, its own duration and the tokens it used."""
    start = time.perf_counter()  # this call's own clock
    response = await client.messages.create(  # await: the other calls run meanwhile
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": prompt}]
    )
    # A cut-off reply counts as a failure, which the fan-in will record.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    text = "".join(b.text for b in response.content if b.type == "text")  # the answer
    tokens = response.usage.input_tokens + response.usage.output_tokens  # billed tokens
    return text, time.perf_counter() - start, tokens


# Fan out, wait at the barrier, check the quorum, then synthesize what came back.
async def research(subtasks: list[dict]) -> str:
    # Step 1: refuse to parallelize subtasks that depend on each other.
    if not independent(subtasks):
        raise ValueError("these subtasks depend on each other: run them in sequence")

    # Steps 2-3, FAN-OUT: start every call now, each under its own timeout.
    # Step 4: gather is the synchronization barrier; await returns once all are back.
    start = time.perf_counter()  # wall-clock time for the whole fan-out
    results = await asyncio.gather(
        *(asyncio.wait_for(call(s["prompt"]), TIMEOUT_S) for s in subtasks),
        return_exceptions=True,  # one failure must not cancel the others
    )
    wall = time.perf_counter() - start  # how long the parallel calls took together

    # Step 5, FAN-IN: keep successes, record failures.
    done: dict[str, tuple[str, float, int]] = {}  # id -> (text, seconds, tokens)
    failed: dict[str, str] = {}  # id -> the kind of error
    # Results come back in subtask order; an exception marks a failed branch.
    for s, result in zip(subtasks, results):
        if isinstance(result, BaseException):
            failed[s["id"]] = type(result).__name__  # e.g. TimeoutError
        else:
            done[s["id"]] = result  # a success: keep it for the synthesis
    print(f"fan-in: {len(done)} of {len(subtasks)} ok, failed: {failed or 'none'}")
    # Step 6: go on only with enough successes.
    if len(done) < QUORUM:  # PARTIAL FAILURE: too little to synthesize from
        raise RuntimeError(f"no quorum: {len(done)} succeeded, {QUORUM} needed")

    # Step 7, SYNTHESIS: one more call combines whatever made it through the barrier.
    notes = "\n\n".join(f"[{k}]\n{text}" for k, (text, _, _) in done.items())  # by topic
    brief, _, synth_tokens = await call(  # missing topics are named, not hidden
        "Combine these notes into a 150-word market brief on e-bikes in Germany. "
        f"Missing topics: {', '.join(failed) or 'none'}; say so if any.\n\n{notes}"
    )

    # Step 8, LATENCY vs COST: parallel saves wall-clock time, not tokens.
    serial = sum(seconds for _, seconds, _ in done.values())  # the calls back to back
    tokens = sum(n for _, _, n in done.values()) + synth_tokens  # same either way
    print(f"latency: fan-out took {wall:.1f}s; the same calls in sequence "
          f"~{serial:.1f}s ({serial / wall:.1f}x)")  # the speed-up
    print(f"cost: {tokens} tokens (successful calls + synthesis), as many as "
          f"in sequence")
    return brief  # the synthesized market brief


# Run the whole fan-out and fan-in once when the file is run directly.
if __name__ == "__main__":
    print(asyncio.run(research(SUBTASKS)))
