"""4A.01 · Clarity, Specificity, and the Cost of Ambiguity

Problem: An on-call support lead needs a short summary of a customer complaint. A
vague prompt ("Summarize this complaint") leaves format, length, audience and
perspective to chance, so the reply's shape varies from run to run, and nobody can
say how much that ambiguity costs.

Solution: Send one complaint with two prompts. The vague prompt names only the task;
the direct prompt states all four constraints, each with its reason, so the model can
apply them to cases the rule does not cover. Code runs each prompt several times,
checks every reply against the same four constraints and prints how often each prompt
met them, so the cost of ambiguity becomes a number you can compare.

Flow:
  Prompts:  one complaint -> vague prompt -> specific prompt with reasons
  Each run: call Claude -> skip a cut-off reply -> check the 4 constraints ↺
  Report:   count passes per constraint -> print vague vs specific

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: re finds first- and second-person pronouns in a reply.
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model, a client that reads ANTHROPIC_API_KEY, and how often each prompt runs.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
RUNS = 3  # one run proves little: a vague prompt can meet a constraint by chance

# Step 1: one complaint, the same input for both prompts. It holds the facts a good
# summary must keep: the order id, what went wrong and what the customer wants.
COMPLAINT = """\
I ordered a desk lamp (order A-1001) on 14 September and it was due on the 18th.
It came on the 25th, a week late, and the box was crushed. The base is cracked and
the lamp wobbles. I need it for my home office, so please send a replacement this
week or give me my money back. This is the second time this has happened. - Dana"""

# Step 2: the vague prompt names the task and nothing else.
VAGUE = f"Summarize this complaint.\n\n{COMPLAINT}"

# Step 3: DIRECT INSTRUCTION: say what you want instead of hoping the model guesses it.
# Each constraint carries its reason, so the model can apply it to cases the rule
# itself does not cover. The prompt states format, length, audience and perspective,
# asks for no preamble, and puts the complaint last in <complaint> tags.
SPECIFIC = f"""Summarize the customer complaint below for our on-call support lead.

- Format: exactly 3 bullet points, each starting with "- ", because the lead reads
  these on a phone and scans them.
- Length: 60 words or fewer in total, because the lead triages many complaints an
  hour.
- Audience: include the order id, what went wrong and what the customer wants,
  because those three facts decide who handles it and how fast.
- Perspective: third person ("the customer"), because the summary is forwarded to
  the warehouse team, not sent to the customer.

Respond directly without preamble.

<complaint>
{COMPLAINT}
</complaint>"""


# One model call. Returns the summary, or None when the reply did not finish, so a
# refused or cut-off reply is never scored as a failed constraint.
def summarize(prompt: str) -> str | None:
    # Step 4: call Claude with the prompt as the only user message.
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        messages=[{"role": "user", "content": prompt}],  # the whole prompt, nothing else
    )
    # Step 5: skip a reply that did not end normally.
    if response.stop_reason != "end_turn":  # refusal or max_tokens: not scored
        return None
    return "".join(b.text for b in response.content if b.type == "text")  # the reply text


# Step 6: score one reply against the four constraints, one pass/fail per constraint.
def check(summary: str) -> dict[str, bool]:
    """One simple code check per constraint, applied the same way to both prompts."""
    # Non-empty lines, and the ones among them that are bullet points.
    lines = [line.strip() for line in summary.strip().splitlines() if line.strip()]
    bullets = [line for line in lines if line.startswith(("- ", "* ", "• "))]
    text = summary.lower()  # lower case, so the word checks ignore capitals
    # PERSPECTIVE is a heuristic: "customer" is named, and no first- or second-person
    # pronoun appears. It can be fooled; a judge model would be the next step up.
    pronouns = re.findall(r"\b(i|me|my|we|our|you|your)\b", text)
    # The keys double as the row names of the results table.
    return {
        "format: 3 bullets only": len(bullets) == 3 == len(lines),  # bullets, nothing else
        "length: <= 60 words": len(summary.split()) <= 60,  # a plain word count
        "audience: id + issue + ask": "a-1001" in text  # the order id,
        and any(word in text for word in ("late", "crack", "damage", "broken"))  # the issue
        and any(word in text for word in ("replacement", "refund", "money back")),  # the ask
        "perspective: 3rd person*": "customer" in text and not pronouns,  # the heuristic
    }


# Runs one prompt RUNS times and scores each reply. Also keeps one reply to show.
def evaluate(prompt: str) -> tuple[list[dict[str, bool]], int, str]:
    """Run a prompt RUNS times. Errors are counted apart, never scored as a fail."""
    results, errors, first = [], 0, ""  # scores per run, error count, a sample reply
    for _ in range(RUNS):  # ↺ steps 4-6, once per run
        summary = summarize(prompt)  # Steps 4-5: call Claude; None if it didn't finish
        if summary is None:
            errors += 1  # counted apart, never as a failed constraint
            continue
        first = first or summary  # keep the first good reply for printing
        results.append(check(summary))  # Step 6: score this reply
    return results, errors, first


# Run both prompts on the same complaint, show one reply each, then compare scores.
if __name__ == "__main__":
    scores = {}  # prompt name -> (scores per run, error count)
    # Only the wording of the request differs between the two runs.
    for name, prompt in (("vague", VAGUE), ("specific", SPECIFIC)):
        results, errors, first = evaluate(prompt)
        scores[name] = (results, errors)  # kept for the table below
        print(f"--- {name} prompt, first reply ---\n{first or '(no reply)'}\n")

    # Step 7: THE COST OF AMBIGUITY: how often each prompt met each constraint.
    print(f"{'constraint':28}{'vague':>10}{'specific':>10}")  # table header
    for constraint in check(""):  # check("") is only used for the constraint names
        cells = []  # one "met/runs" cell per prompt
        for results, _ in scores.values():
            met = sum(result[constraint] for result in results)  # runs that passed
            cells.append(f"{met}/{len(results)}")
        # Step 8: print vague vs specific side by side, one row per constraint.
        print(f"{constraint:28}{cells[0]:>10}{cells[1]:>10}")
    # Errors get their own row, so a refused run never looks like a failed constraint.
    errors = [str(errors) for _, errors in scores.values()]
    print(f"{'errors (not scored)':28}{errors[0]:>10}{errors[1]:>10}")
    print("* heuristic: pronoun check, not a judgement of the whole text")  # footnote
