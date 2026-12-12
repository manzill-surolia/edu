"""4B.03 · Chain-of-Thought — Prompting for Visible Reasoning

Problem: A refund decision under a short policy needs its reasoning visible, for an
audit log and for a reviewer. The dated pattern, asking for step-by-step reasoning in
<thinking> tags in the reply, is not needed on Opus 5.5, which always thinks before it
answers, and asking it to write out its own reasoning can be declined with
stop_reason "refusal" (category "reasoning_extraction").

Solution: Make the reasoning visible the current way: thinking is configured, not
prompted. Summarized thinking blocks go to an audit log; a reviewer gets a structured
justification (facts and policy clause) written before the decision. A refusal for
reasoning extraction falls back to the audit path, which asks for the decision alone;
any other refusal goes to human review.

Flow:
  Ask:      policy + order + task -> summarized thinking -> thinking to audit log -> parse JSON
  Reviewer: justification schema -> facts and clause before decision
  Refusal:  read the category -> others go to human review -> extraction retries decision-only

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the decision; logging writes the audit trail.
import json
import logging

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, a client that reads ANTHROPIC_API_KEY, and an audit logger whose
# lines start with "audit |" so they stand apart from the decisions.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
logging.basicConfig(level=logging.INFO, format="  audit | %(message)s")  # INFO and up
audit = logging.getLogger("refund-audit")

# The policy, with clause ids the justification can cite. R4 sends anything else to a
# person.
POLICY = """<refund_policy>
R1. Unopened items: full refund within 30 days of delivery.
R2. Opened items: full refund within 14 days of delivery if they are faulty.
R3. Clearance items are final sale unless they are faulty.
R4. Anything the rules above don't cover goes to a human reviewer.
</refund_policy>"""

# Two requests: a faulty opened item inside 14 days, and a working clearance item.
ORDERS = {
    "A-1001": "SKU-7, 89 EUR, delivered 2026-09-10, opened. The customer says it "
              "stops charging after two days. Refund requested 2026-09-21.",  # faulty, day 11
    "A-1002": "SKU-7 from clearance, 45 EUR, delivered 2026-09-01, opened, works. "
              "The customer changed their mind. Refund requested 2026-09-20.",  # clearance
}

# DATED PATTERN, shown as a comment only:
#   "Think step by step inside <thinking> tags, then give the decision in <answer>."
# It got reasoning out of models that did not think on their own. Opus 5.5 always
# thinks before it answers, so the prompt doesn't need to ask, and asking it to write
# its own reasoning into the reply can be declined: stop_reason "refusal" with
# stop_details.category "reasoning_extraction". Configure thinking instead, and ask
# for what the reader of the answer actually needs.

# Step 5: the reviewer's schema: a justification object, then the decision.
JUSTIFIED = {
    "type": "object",
    "properties": {
        # Step 6: JUSTIFICATION BEFORE DECISION: properties are written in schema order,
        # so the decision follows the facts and the clause it rests on. It explains the
        # decision to a reviewer; it is not a replay of the model's thinking.
        "justification": {
            "type": "object",
            "properties": {
                "facts_relied_on": {"type": "array", "items": {"type": "string"}},  # evidence
                "policy_clause": {"type": "string", "enum": ["R1", "R2", "R3", "R4"]},
                "why_it_applies": {"type": "string"},  # how the clause fits the facts
            },
            "required": ["facts_relied_on", "policy_clause", "why_it_applies"],  # all three
            "additionalProperties": False,
        },
        # The decision comes last, from a closed set.
        "decision": {"type": "string", "enum": ["refund", "deny", "human_review"]},
    },
    "required": ["justification", "decision"],  # both, always
    "additionalProperties": False,
}
# The fallback schema: the same decision field and nothing else.
DECISION_ONLY = {
    "type": "object",
    "properties": {"decision": JUSTIFIED["properties"]["decision"]},  # reuse the enum
    "required": ["decision"],
    "additionalProperties": False,
}


# A custom exception, so a refusal can be caught apart from other errors.
class Refused(Exception):
    """The response ended with stop_reason "refusal"; the message is the category."""


# One decision call: policy, order and task in, parsed JSON out. The thinking
# summaries go to the audit log on the way.
def ask(order_id: str, task: str, schema: dict) -> dict:
    # Step 1: the policy, the order in its own tag, then the task.
    prompt = f"{POLICY}\n<order id=\"{order_id}\">{ORDERS[order_id]}</order>\n\n{task}"
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        # Step 2: VISIBLE REASONING, the supported way: ask for summarized thinking.
        thinking={"type": "adaptive", "display": "summarized"},
        output_config={"format": {"type": "json_schema", "schema": schema}},  # JSON reply
        messages=[{"role": "user", "content": prompt}],
    )
    # A refusal becomes a Refused exception carrying its category.
    if response.stop_reason == "refusal":
        # Branch on stop_reason; stop_details is informational and may be None.
        details = response.stop_details
        raise Refused(details.category if details else None)
    if response.stop_reason != "end_turn":  # e.g. max_tokens: the JSON may be cut off
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    # Step 3: AUDIT LOG: the thinking summaries are kept for review, never shown to
    # customers.
    for block in response.content:
        if block.type == "thinking" and block.thinking:
            audit.info("%s %s", order_id, block.thinking)
    # Step 4: the text block holds the JSON that matches the schema.
    return json.loads("".join(b.text for b in response.content if b.type == "text"))


# The reviewer path: ask for the facts and the clause, then the decision.
def explain_for_reviewer(order_id: str) -> dict:
    """WHEN THE READER NEEDS THE WHY: a structured justification, then the decision."""
    return ask(order_id, "Decide this refund request under the policy. A reviewer "
               "checks each decision against the policy, so name the facts you relied "
               "on and the clause that applies.", JUSTIFIED)


# The audit path: ask only for the decision; the why is in the thinking summaries.
def decide_with_audit(order_id: str) -> dict:
    """The decision alone. The why lives in the audit log's thinking summaries."""
    result = ask(order_id, "Decide this refund request under the policy.",
                 DECISION_ONLY)
    return {**result, "justification": "see the audit log"}


# Try the reviewer path first, and fall back by the refusal's category.
def decide(order_id: str) -> dict:
    """HANDLE A REFUSAL: check stop_reason, report the category, fall back."""
    try:
        return explain_for_reviewer(order_id)
    except Refused as refusal:
        category = refusal.args[0]  # Step 7: read the refusal's category
        print(f"  refused: stop_details.category = {category}")
    # Step 8: any other category goes to a person.
    if category != "reasoning_extraction":
        return {"decision": "human_review", "justification": f"declined: {category}"}
    # Step 9: retrying the same prompt (or another model) does not fix
    # reasoning_extraction. Stop asking for the why in the reply and read it from
    # summarized thinking.
    try:
        return decide_with_audit(order_id)
    except Refused:
        return {"decision": "human_review", "justification": "declined twice"}  # a person decides


# Decide each order and print the result as JSON.
if __name__ == "__main__":
    for order_id in ORDERS:  # A-1001, then A-1002
        print(f"{order_id}:")
        print(json.dumps(decide(order_id), indent=2))
