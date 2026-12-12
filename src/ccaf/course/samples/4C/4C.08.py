"""4C.08 · Building a Prompt Evaluation Workflow

Problem: Support tickets are sorted into five categories, and a new prompt (v2)
is meant to beat the current one (v1). Trying a few tickets by hand can't tell a
real gain from chance. One accuracy number hides trade-offs between labels,
errors and truncated answers get mixed in with wrong answers, an eval that calls
a copy of the code tests the wrong thing, and a better overall score can still
break cases v1 got right.

Solution: A prompt eval end to end: a labelled dataset, a runner over the real
entry point, a code grader, and a report per prompt version: accuracy with its
noise floor, precision and recall per label, errors kept apart from wrong
answers, and regressions. A person approves the dataset first, and a short pilot
run checks the runner before the full runs.

Flow:
  Prepare: labelled test cases -> code grader -> pilot on 3 cases
  Run:     v1 baseline, then v2 -> each case via classify() -> grade, or record the error
  Report:  accuracy and noise floor -> precision, recall per label -> v2 vs v1 gap -> regressions

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library tools for parsing, statistics and running cases in parallel.
import json
import math  # the noise floor: 1 / sqrt(n)
from collections import defaultdict  # grades grouped per case
from concurrent.futures import ThreadPoolExecutor  # a few cases at once

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
REPS = 1  # runs per case; raise it to see how much answers vary between runs
# The closed set of labels, and the output schema that keeps the answer inside it.
LABELS = ["refund", "shipping", "product", "account", "other"]
SCHEMA = {
    "type": "object",
    "properties": {"category": {"type": "string", "enum": LABELS}},  # one label only
    "required": ["category"],
    "additionalProperties": False,
}
# The two prompt versions under test: v1 is the current prompt, v2 the candidate.
PROMPTS = {
    "v1": "Classify this support ticket from an online shop.",  # no categories defined
    "v2": "Classify this support ticket from an online shop, so it reaches the team "
    "that can act on it.\n<categories>\nrefund: money back for an order or item\n"
    "shipping: where a parcel is, delivery dates, delivery address\n"  # each label defined
    "product: questions about an item, stock, sizes, features\n"
    "account: login, password, email address, saved payment cards\n"  # one line per label
    "other: anything else, such as praise or partnership requests\n</categories>\n"
    "When a ticket raises two issues, pick the one the customer asks us to act on.",
}

# Step 1 (INPUTS): labelled and approved by a person as a fair picture of real traffic
# before anything runs. t11-t15 are hard: sarcasm, German, two issues, and so on.
# Each line is "id | expected label | ticket", split into those three fields.
CASES = [line.split(" | ") for line in """\
t01 | shipping | Where is my parcel? Order A-1001 left the warehouse a week ago.
t02 | refund | The SKU-7 lamp arrived broken. Please refund me.
t03 | product | Is the SKU-7 lamp dimmable?
t04 | account | I can't log in: the password reset email never arrives.
t05 | shipping | Please send order A-1002 to 4 Elm Street instead.
t06 | refund | I sent A-1003 back two weeks ago and still have no money.
t07 | product | Will SKU-12 be back in stock before December?
t08 | account | Please change the email address on my account.
t09 | other | Just wanted to say the packaging was lovely. Thanks!
t10 | other | Do you sponsor school events?
t11 | shipping | Tracking says 'delivered' and my porch is still empty. Great job.
t12 | refund | Die Lampe ist kaputt angekommen. Ich möchte mein Geld zurück.
t13 | refund | Reset link is broken, but first: refund the double charge on A-1005.
t14 | product | Before I order: will SKU-7 cope with a cold garage?
t15 | account | Why is my old card still saved after I asked you to remove it?
""".splitlines()]  # 15 cases, each [id, expected label, ticket]


# A truncated answer is its own outcome: not wrong, not an error, just not scored.
class Truncated(Exception):
    """The answer hit max_tokens. Recorded apart from wrong answers."""


# Step 5: the real entry point. The eval calls the same function production does.
def classify(ticket: str, prompt_version: str) -> str:
    """The entry point production calls. The eval calls it too, never a copy."""
    response = client.messages.create(
        model=MODEL, max_tokens=4000, system=PROMPTS[prompt_version],  # v1 or v2
        messages=[{"role": "user", "content": ticket}],
        output_config={"effort": "low",
                       "format": {"type": "json_schema", "schema": SCHEMA}},  # one label
    )
    if response.stop_reason == "max_tokens":  # cut off: not a wrong answer
        raise Truncated(ticket)
    if response.stop_reason != "end_turn":  # refused or stopped otherwise: an error
        raise RuntimeError(f"stopped: {response.stop_reason}")
    text = "".join(b.text for b in response.content if b.type == "text")
    return json.loads(text)["category"]  # just the label


# Step 2: the grader. The output is a label from a closed set, so plain code grades it.
def grade(label: str, expected: str) -> bool:
    """STEP 2, GRADER: the output is a label from a closed set, so code grades it:
    exact match after normalising (enum casing is not guaranteed). A person checks
    a few graded rows before the grader is trusted."""
    return label.strip().lower() == expected


# Steps 5-6: runs one case once and records a row with a status: ok (graded),
# truncated or error. Only ok rows are scored later.
def run_case(case: list[str], version: str, rep: int) -> dict:
    case_id, expected, ticket = case  # one parsed line of CASES
    row = {"id": case_id, "rep": rep, "expected": expected, "status": "ok"}
    try:
        label = classify(ticket, version)  # Step 5: through the real entry point
        row.update(label=label.strip().lower(), correct=grade(label, expected))  # Step 6
    except Truncated:
        row["status"] = "truncated"  # Step 6: recorded, but kept out of the score
    except (anthropic.APIError, RuntimeError, ValueError) as exc:
        row.update(status="error", error=repr(exc))  # plumbing, not a wrong answer
    return row


# Runs every case (reps times each) for one prompt version and returns all the rows.
def run(version: str, cases: list = CASES, reps: int = REPS) -> list[dict]:
    jobs = [(case, rep) for case in cases for rep in range(reps)]  # every case x rep
    # BOUNDED CONCURRENCY: a few requests in flight, well under the rate limit.
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(lambda job: run_case(job[0], version, job[1]), jobs))


# Formats part/whole as a percentage, or "-" when there is nothing to divide by.
def ratio(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "-"


# Steps 7-8: prints one version's report and returns its accuracy.
def report(version: str, rows: list[dict]) -> float:
    # Step 7: accuracy over the scored rows only, with its noise floor.
    scored = [r for r in rows if r["status"] == "ok"]  # errors are never scored
    accuracy = sum(r["correct"] for r in scored) / max(len(scored), 1)
    # NOISE FLOOR: gaps smaller than about 1/sqrt(n·reps) can be chance.
    noise = 1 / math.sqrt(max(len(scored), 1))
    # Errors and truncations are counted and shown, never scored.
    skipped = {s: sum(r["status"] == s for r in rows) for s in ("error", "truncated")}
    print(f"{version}: accuracy {accuracy:.0%} +/- {noise:.0%} over {len(scored)} "
          f"scored runs; not scored: {skipped['error']} errors, "  # kept apart
          f"{skipped['truncated']} truncated")
    # Step 8 (PER-LABEL METRICS): accuracy alone hides trade-offs.
    for label in LABELS:
        hits = sum(r["label"] == label == r["expected"] for r in scored)  # said and right
        said = sum(r["label"] == label for r in scored)  # times it said this label
        truth = sum(r["expected"] == label for r in scored)  # times it was this label
        print(f"  {label:9} precision {ratio(hits, said):>4}  "
              f"recall {ratio(hits, truth):>4}")
    return accuracy


# Step 10's input: which cases a version got right, by majority over the reps.
def right_cases(rows: list[dict]) -> dict[str, bool]:
    """Case id -> right in most scored reps. Cases never scored are left out."""
    grades = defaultdict(list)  # case id -> [correct, ...] over the reps
    for r in rows:
        if r["status"] == "ok":  # only scored rows count
            grades[r["id"]].append(r["correct"])
    return {case: sum(g) / len(g) > 0.5 for case, g in grades.items()}


# A pilot, then the baseline and candidate runs, then the comparison.
if __name__ == "__main__":
    # Step 3 (PILOT): a few cases once. Read the rows, not only the score: does
    # every row have a status and a label? Fix the runner before a full run.
    for row in run("v1", CASES[:3]):
        print("pilot", row)
    # Step 4 (BASELINE): the current prompt (v1) on every case, then the candidate.
    results = {version: run(version) for version in PROMPTS}  # steps 5-6 per version
    accuracy = {version: report(version, rows) for version, rows in results.items()}
    # Step 9: is the gap between v2 and v1 bigger than the noise floor?
    noise = 1 / math.sqrt(len(CASES) * REPS)  # 1/sqrt(n·reps), as in report()
    gap = accuracy["v2"] - accuracy["v1"]
    print(f"v2 - v1 = {gap:+.0%}; noise floor +/-{noise:.0%}: "
          + ("a real difference" if abs(gap) > noise else "could be chance"))
    # Step 10 (REGRESSIONS): cases v1 got right that v2 now gets wrong.
    v1, v2 = right_cases(results["v1"]), right_cases(results["v2"])
    regressions = [case for case, ok in v1.items() if ok and v2.get(case) is False]
    print("Regressions (v1 right, v2 wrong):", ", ".join(regressions) or "none")
