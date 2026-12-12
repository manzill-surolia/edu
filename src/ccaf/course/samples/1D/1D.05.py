"""1D.05 · Fallback Chains and Graceful Degradation

Problem: When the main model is down, refuses, or its id is wrong, a support bot
either fails outright or quietly serves a weaker answer that downstream code
treats as normal, so a ticket gets auto-closed on a stale cached reply. A broken
fallback step is found only halfway through an outage, and a refund decided by a
canned answer would move real money.

Solution: An ordered fallback chain, checked at startup: Opus with server-side
refusal fallback, then Sonnet, then a cached answer, then a static reply that
cannot fail. Every Result says whether it is degraded and downstream code honours
that flag, turning automatic actions off. Irreversible actions such as refunds
never degrade: if the primary path fails they escalate to a human.

Flow:
  Startup:    check every step -> model ids exist, fallbacks have content
  Answer:     Opus with server-side fallback -> Sonnet -> cached answer -> static reply
  Downstream: degraded? -> notice shown, auto-actions off
  Refund:     primary path only -> failed? escalate to a human

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: logging records each step that fails; dataclass and Callable
# type the results and the chain's steps.
import logging
from dataclasses import dataclass
from typing import Callable

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The primary model, the model the chain falls back to, and one shared client.
MODEL = "claude-opus-5-5"
FALLBACK_MODEL = "claude-sonnet-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

# Each failed step is logged as a warning before the next one is tried.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("fallback")

# What the steps serve. Both model steps share one system prompt.
SYSTEM = "You answer customer questions for a small online shop. Be brief."
# Possibly stale: saved from an earlier good answer, with the date it was saved.
CACHE = {"refund": ("Refunds reach your card 3-5 days after approval.", "2026-08-14")}
STATIC_REPLY = "Sorry, I can't answer right now. A person will email you within a day."
FORCE_FAIL: set[str] = set()  # demo flag: names of steps to fail on purpose


# What every step returns. degraded tells downstream code how far to trust it.
@dataclass
class Result:
    text: str  # the answer
    served_by: str  # which model or step produced it
    degraded: bool  # the DEGRADATION SIGNAL every downstream component reads


# Raised when a step has no usable answer, so the chain moves on to the next one.
class StepFailed(Exception):
    """A step in the chain could not produce an answer."""


# A refusal or a cut-off reply counts as a failed step, not as an answer.
def text_of(response) -> str:
    if response.stop_reason in ("refusal", "max_tokens"):
        raise StepFailed(f"stop_reason={response.stop_reason}")  # try the next step
    return "".join(b.text for b in response.content if b.type == "text")


# ---------------------------------------------------------------- the chain
# Step 3: the best answer. Opus, with the API's own fallback for refusals.
def primary(question: str) -> Result:
    # SERVER-SIDE FALLBACK (beta): if Opus's safety classifiers decline, the API
    # re-runs the request on a recommended fallback model inside this same call.
    # A "refusal" that still comes back means every model in that chain declined.
    response = client.beta.messages.create(
        model=MODEL, max_tokens=16000, system=SYSTEM,  # Opus first
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",  # opt in
        messages=[{"role": "user", "content": question}],
    )
    return Result(text_of(response), response.model, degraded=False)  # who answered


# Step 4: a different model, for when the whole primary call fails (outage, wrong id).
def secondary(question: str) -> Result:
    response = client.messages.create(
        model=FALLBACK_MODEL, max_tokens=16000, system=SYSTEM,  # Sonnet, same prompt
        messages=[{"role": "user", "content": question}],
    )
    return Result(text_of(response), FALLBACK_MODEL, degraded=False)  # still a live answer


# Step 5: a saved answer, if one matches. Degraded, and dated so the reader can judge it.
def cached(question: str) -> Result:
    for topic, (text, saved) in CACHE.items():
        if topic in question.lower():  # a crude topic match
            return Result(f"{text} (as of {saved})", "cache", degraded=True)
    raise StepFailed("no cached answer for this question")


# ORDERED CHAIN: best first; the last step cannot fail.
CHAIN: list[tuple[str, Callable[[str], Result]]] = [
    ("primary", primary), ("secondary", secondary), ("cache", cached),  # steps 3-5
    # Step 6: a fixed apology. It always works, and it is always degraded.
    ("static", lambda question: Result(STATIC_REPLY, "static", degraded=True)),
]


# ---------------------------------------------------------------- startup check
def validate_chain() -> None:
    """PRE-VALIDATION: find a broken step at startup, not halfway through an outage."""
    # Step 1: every step must be something the chain can call.
    for name, step in CHAIN:
        if not callable(step):
            raise RuntimeError(f"fallback step {name!r} is not callable")
    # Step 2: both model ids must exist, and the degraded steps need something to serve.
    for model in (MODEL, FALLBACK_MODEL):
        client.models.retrieve(model)  # raises NotFoundError if the id is wrong
    if not CACHE or not STATIC_REPLY:
        raise RuntimeError("the degraded steps have nothing to serve")
    log.info("chain ready: %s", " -> ".join(name for name, _ in CHAIN))  # the order


# Runs one step. The demo flag can make a step fail on purpose, to show the chain move on.
def run_step(name: str, step: Callable[[str], Result], question: str) -> Result:
    if name in FORCE_FAIL:
        raise StepFailed("forced failure (demo flag)")  # pretend this step broke
    return step(question)


# Steps 3-6: try each step in order and return the first answer that works.
def answer(question: str) -> Result:
    for name, step in CHAIN:
        try:
            return run_step(name, step, question)  # the first step that works wins
        except (StepFailed, anthropic.APIError) as exc:  # any API error falls through too
            log.warning("%s failed (%s); trying the next step", name, exc)
    raise AssertionError("unreachable: the static step never fails")


# ---------------------------------------------------------------- downstream
# Steps 7-8: downstream code reads the flag, not the text, to decide what it may do.
def respond(result: Result) -> None:
    """Downstream: acts on the degraded flag, never on guesses about the text."""
    auto_actions = not result.degraded  # e.g. auto-close the ticket, send a coupon
    if result.degraded:  # Step 7
        print("[Limited answer: the assistant is running in a reduced mode.]")  # Step 8
    print(f"{result.text}\n  served by {result.served_by}, "
          f"auto-actions {'on' if auto_actions else 'off'}")


# ---------------------------------------------------------------- refunds
# Steps 9-10: an irreversible action. It may use the primary path only, never a fallback.
def issue_refund(order_id: str, amount: float) -> dict:
    """HIGH RISK, IRREVERSIBLE: the primary path or a human. Never cache or static."""
    # The policy and the request, for the model to decide on.
    question = (f"Policy: delivered orders get refunds up to $100. Order {order_id} "
                f"was delivered; ${amount:.2f} requested. Reply APPROVE or DENY.")
    try:
        decision = run_step(*CHAIN[0], question)  # Step 9: the primary step only
    except (StepFailed, anthropic.APIError) as exc:
        # Step 10 (ESCALATE, don't degrade): a stale or canned answer must never move money.
        return {"ticket": f"ESC-{order_id}", "queue": "refund-review",
                "amount": amount, "why": f"primary path failed: {exc}"}
    return {"order_id": order_id, "decision": decision.text.strip()}  # the live decision


# Check the chain, fail the top steps one at a time, then ask for a refund.
if __name__ == "__main__":
    validate_chain()  # steps 1-2
    question = "How long does a refund take to reach my card?"
    # Fail the primary, then the secondary too: the answer degrades step by step.
    for step in ("primary", "secondary"):
        FORCE_FAIL.add(step)
        print(f"\n--- failing on purpose: {', '.join(sorted(FORCE_FAIL))}")
        respond(answer(question))  # steps 3-8
    # The primary is still forced to fail, so the refund must escalate.
    print("\n--- refund request while the primary is down")
    print(issue_refund("A-1001", 60.00))  # steps 9-10
