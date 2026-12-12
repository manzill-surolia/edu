"""1D.01 · Multi-Agent Cost and Fit

Problem: Splitting a task across an orchestrator and subagents isn't free. The
orchestrator pays for planning and synthesis, every subagent pays for its own
context plus a copy of the brief, and dependent steps can't run in parallel. One
agent has a cost too: it resends its growing history on every turn until its
context is crowded. Picking a design without numbers wastes tokens or quality.

Solution: A back-of-envelope calculator for the token economics and latency tax
of both designs. It prices every model call and adds up tokens, sequential and
parallel wall clock, and the largest prompt any call reads. A simple fit rule
then picks the design: multi-agent only when the subtasks are independent, one
context window would be crowded, and the latency or quality gain pays for the
extra tokens.

Flow:
  Single agent: add each subtask to the history -> resend it all every turn -> final answer
  Orchestrator: lead plans subtasks -> subagents in fresh contexts -> lead synthesizes
  Fit rule:     subtasks independent? -> window crowded? -> gain beats token cost? -> pick design

Run: python 1D.01.py (offline, standard library only).
"""

# Standard library only: dataclass gives tidy records for scenarios and estimates.
from dataclasses import dataclass

# USD per 1M tokens (input, output). List prices as of 2026-09; check current pricing.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),    # the capable lead model
    "claude-sonnet-5-5": (2.00, 10.00),  # a mid-priced option
    "claude-haiku-4-5": (1.00, 5.00),    # a cheap, fast worker model
}
# Fixed overheads, charged on top of the scenario's own tokens.
SETUP = 2_500  # system prompt + tool definitions that every fresh agent loads
PLAN_PER_TASK = 150  # tokens of plan the orchestrator writes per subtask


# One workload to estimate. The token sizes are your own guesses or measurements.
@dataclass
class Scenario:
    name: str  # shown in the report
    subtasks: int  # how many pieces the work splits into
    brief: int  # the task description every agent needs
    context: int  # tokens each subtask reads: documents, tool results
    output: int  # tokens each subtask writes
    final: int  # tokens in the final answer
    independent: bool  # can subtasks run without each other's results?
    quality_gain: float = 1.0  # from your evals: multi-agent score / single score


# Running totals for one design: tokens, dollars, wall clock and peak prompt size.
@dataclass
class Estimate:
    tokens: int = 0  # input + output tokens over all calls
    cost: float = 0.0  # USD over all calls
    seq_s: float = 0.0  # wall clock if every call runs one after another
    par_s: float = 0.0  # wall clock with subagents running side by side
    peak: int = 0  # largest prompt any single call had to read

    # Every model call in both designs goes through here, so the totals compare fairly.
    def call(self, model: str, inp: int, out: int) -> float:
        """Account for one model call and return its rough latency in seconds."""
        price_in, price_out = PRICES[model]  # USD per 1M tokens for this model
        self.tokens += inp + out
        self.cost += (inp * price_in + out * price_out) / 1_000_000  # tokens -> dollars
        self.peak = max(self.peak, inp)  # crowding depends on the biggest single prompt
        # A rough latency model: fixed overhead, plus time to read and time to write.
        seconds = 1.0 + inp / 20_000 + out / 60  # overhead + reading + writing
        self.seq_s += seconds  # serial wall clock: every call adds its time
        return seconds


# ---------------------------------------------------------------- single agent
# SINGLE AGENT (steps 1-3): one context that grows with every subtask it finishes.
def single_agent(s: Scenario, model: str = "claude-opus-5-5") -> Estimate:
    # The history starts with the setup and the brief.
    est, history = Estimate(), SETUP + s.brief
    for _ in range(s.subtasks):
        # Step 1 (GROWING CONTEXT): this subtask's documents join the history.
        # (Prompt caching would make the resend cheaper; left out to stay simple.)
        history += s.context
        # Step 2: each turn resends the brief and all earlier work.
        est.call(model, history, s.output)
        history += s.output  # this turn's output is part of the next turn's prompt
    # Step 3: the final answer reads the whole history one more time.
    est.call(model, history, s.final)
    est.par_s = est.seq_s  # one agent, one thread of work
    return est


# ---------------------------------------------------------------- orchestrator
# ORCHESTRATOR (steps 4-6): a lead model plans, cheaper subagents work, the lead combines.
def orchestrated(
    s: Scenario, lead: str = "claude-opus-5-5", worker: str = "claude-haiku-4-5"
) -> Estimate:
    est = Estimate()  # the totals for this design
    # Step 4: the lead reads the brief and writes a short plan for each subtask.
    plan = est.call(lead, SETUP + s.brief, PLAN_PER_TASK * s.subtasks)
    # Step 5 (SUBAGENTS): a fresh context each, so the brief is paid for N times, but no
    # subagent reads another's documents. A cheaper worker model is often enough.
    subs = []  # each subagent's latency, for the parallel wall clock
    for done in range(1, s.subtasks + 1):
        # A subagent's prompt: setup, brief, its slice of the plan and its own documents.
        prompt = SETUP + s.brief + PLAN_PER_TASK + s.context
        subs.append(est.call(worker, prompt, s.output))  # the cheaper worker model
        if not s.independent:
            # HANDOFF: dependent steps route back through the lead between subagents.
            est.call(lead, SETUP + s.brief + done * s.output, PLAN_PER_TASK)
    # Step 6 (SYNTHESIS): the lead reads the subagents' outputs, not their contexts.
    synth = est.call(lead, SETUP + s.brief + s.subtasks * s.output, s.final)
    # LATENCY TAX: planning and synthesis are serial overhead. In parallel the wall
    # clock is the slowest subagent plus that overhead; dependent work stays serial.
    est.par_s = plan + max(subs) + synth if s.independent else est.seq_s
    return est


# ---------------------------------------------------------------- fit rule
# FIT RULE (steps 7-10): multi-agent must win on every count, or one agent is better.
def fits_multi_agent(
    s: Scenario, single: Estimate, multi: Estimate, crowded_at: int = 100_000
) -> tuple[bool, str]:
    """FIT RULE: go multi-agent only when all three conditions hold."""
    # Step 7: dependent subtasks can't run side by side, so there is no speed-up to buy.
    if not s.independent:
        return False, "subtasks depend on each other, so nothing runs in parallel"
    # Step 8 (CONTEXT CROWDING): quality drops well before the hard context-window limit.
    if single.peak < crowded_at:
        return False, f"one window holds it all ({single.peak:,} tokens at peak)"
    # Step 9: how many times more tokens multi-agent burns, against what it buys back.
    multiplier = multi.tokens / single.tokens
    gain = max(single.par_s / multi.par_s, s.quality_gain)  # latency or quality
    if gain < multiplier:
        return False, f"a {gain:.1f}x gain does not pay for {multiplier:.1f}x tokens"
    # Step 10: all three conditions hold, so multi-agent is worth its cost.
    return True, f"{gain:.1f}x gain for {multiplier:.2f}x tokens"


# ---------------------------------------------------------------- report
# Estimates both designs for one scenario, prints them side by side, then the verdict.
def report(s: Scenario) -> None:
    single, multi = single_agent(s), orchestrated(s)  # steps 1-3 and 4-6
    print(f"\n{s.name}")
    # The table's column headings and their widths.
    heads = ("tokens", 11), ("cost $", 9), ("seq s", 7), ("par s", 7), ("peak", 10)
    print(f"  {'design':<28}" + "".join(f"{h:>{w}}" for h, w in heads))
    # One row per design.
    rows = [("single agent", single), (f"orchestrator + {s.subtasks} subagents", multi)]
    for label, e in rows:
        print(
            f"  {label:<28}{e.tokens:>11,}{e.cost:>9.3f}"  # design, tokens, cost
            f"{e.seq_s:>7.0f}{e.par_s:>7.0f}{e.peak:>10,}"  # wall clocks, peak prompt
        )
    # Steps 7-10: the fit rule picks the design and says why.
    fits, why = fits_multi_agent(s, single, multi)
    print(f"  fit: {'multi-agent' if fits else 'single agent'} ({why})")


# Two contrasting workloads: small dependent steps, and big independent ones.
SCENARIOS = [
    # Small and dependent: each step needs the previous one's result.
    Scenario("Refund triage: look up order, check stock, decide", subtasks=3,
             brief=1_500, context=800, output=300, final=400, independent=False),
    # Large and independent: each catalogue can be read on its own.
    Scenario("Stock audit: reconcile 8 supplier catalogues", subtasks=8,
             brief=2_000, context=40_000, output=800, final=1_500, independent=True),
]

# Print the comparison and the fit verdict for each scenario.
if __name__ == "__main__":
    for scenario in SCENARIOS:
        report(scenario)
