"""5B.02 · The Handoff Payload — What the Next Actor Needs

Problem: A customer wants a full EUR 480 refund for a faulty e-bike headlight,
which is over the agent's EUR 100 limit, so the case goes to a person who hasn't
seen the conversation. An escalation that arrives as just a ticket leaves them
to reread the transcript and guess what was tried and what they are asked to
decide, and nothing brings their decision back to the customer.

Solution: An escalation has to arrive as something the next person can act on.
Claude writes the handoff payload from the transcript, against a JSON schema. It
has four required fields (what happened, what was tried, why it was escalated,
and the one decision needed), plus structured context, a priority and a resume
plan. Code validates it, rejecting empty fields, a decision that isn't a single
question, and ids or amounts that aren't in the transcript. A router picks the
queue. The human's decision then goes back to the agent, which closes the loop
with the customer.

Flow:
  Handoff: transcript -> Claude drafts the payload -> code validates it -> route to a queue
  Resume:  human decides -> agent picks the resume plan -> reply to the customer

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses and prints the payload; re checks the amount.
import json
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Step 1: the conversation so far. The handoff must be written from it alone, and
# its ids and amounts must match it exactly.
TRANSCRIPT = """\
Customer (C-2087): The e-bike I bought, order A-1002, has a flickering headlight.
Agent: I checked order A-1002: EUR 480.00, delivered 5 days ago.
Agent: I asked the customer to reseat the light connector. No change.
Agent: I offered a replacement headlight. The customer refused: wants a full refund.
Agent: A refund of EUR 480.00 is over my EUR 100.00 limit, so I am escalating.
Customer: Fine, but I need an answer before Friday, I'm travelling.
"""

# The escalation queues, keyed by the trigger that caused the handoff.
QUEUES = {"over_limit": "refunds-senior", "legal": "legal", "fraud": "risk",
          "technical": "tech-support"}

# The payload schema. Claude's reply must match it, so every field is always there.
SCHEMA = {
    "type": "object",
    "properties": {
        # THE FOUR REQUIRED FIELDS
        "what_happened": {"type": "string", "description": "Facts only, 1-2 lines"},
        "what_was_tried": {"type": "array", "items": {"type": "string"}},  # what failed
        "why_escalated": {"type": "object", "properties": {  # the trigger picks the queue
            "trigger": {"type": "string", "enum": list(QUEUES)},  # a QUEUES key
            "detail": {"type": "string"}},
            "required": ["trigger", "detail"], "additionalProperties": False},
        "decision_needed": {"type": "string",  # one question, for the human
                            "description": "The single question the human answers"},
        # STRUCTURED CONTEXT, ROUTING AND LOOP CLOSURE
        "context": {"type": "object", "properties": {  # ids and amounts, checked later
            "customer_id": {"type": "string"}, "order_id": {"type": "string"},
            "amount": {"type": "number"}, "currency": {"type": "string"},  # e.g. 480, EUR
            "deadline": {"type": "string"}},
            "required": ["customer_id", "order_id", "amount", "currency", "deadline"],
            "additionalProperties": False},
        "priority": {"type": "string", "enum": ["low", "normal", "urgent"]},  # queue order
        "resume": {"type": "object", "properties": {  # what the agent does next, either way
            "if_approved": {"type": "string"}, "if_denied": {"type": "string"}},
            "required": ["if_approved", "if_denied"], "additionalProperties": False},
    },
    "required": ["what_happened", "what_was_tried", "why_escalated",  # all seven
                 "decision_needed", "context", "priority", "resume"],
    "additionalProperties": False,
}


# Step 2: Claude writes the payload for a reader who hasn't seen the conversation.
def draft_payload(transcript: str) -> dict:
    response = client.messages.create(  # structured output: the reply matches SCHEMA
        model=MODEL, max_tokens=4000, output_config={
            "effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        system="Write the handoff for the human who takes over this escalation. They "
               "have not seen the conversation. Copy ids and amounts exactly.",  # checked
        messages=[{"role": "user", "content": transcript}])
    if response.stop_reason != "end_turn":  # a cut-off payload would be broken JSON
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return json.loads("".join(b.text for b in response.content if b.type == "text"))


# Step 3: the checks a schema can't express. Returns the problems (none = usable).
def validate(p: dict, transcript: str) -> list[str]:
    """The schema fixed the shape; these checks make the payload usable."""
    problems = [f"{k} is empty" for k in ("what_happened", "decision_needed")  # NO BLANKS
                if not p[k].strip()]
    if not p["what_was_tried"]:  # the human must know what already failed
        problems.append("what_was_tried is empty: say what has already failed")
    if not p["decision_needed"].rstrip().endswith("?"):  # ONE QUESTION
        problems.append("decision_needed must be one question")
    for key in ("customer_id", "order_id"):  # NO INVENTED IDS
        if p["context"][key] not in transcript:
            problems.append(f"{key} {p['context'][key]!r} is not in the transcript")
    # The amount must appear in the transcript too, written with two decimals.
    if not re.search(rf"{p['context']['amount']:.2f}", transcript):
        problems.append(f"amount {p['context']['amount']} is not in the transcript")
    return problems


# Step 7: the human's decision goes back to an agent, which writes to the customer.
def resume(payload: dict, decision: dict) -> str:
    """LOOP CLOSURE: the decision goes back to an agent, which tells the customer."""
    response = client.messages.create(
        model=MODEL, max_tokens=4000, output_config={"effort": "low"},  # a short reply
        system="You are the support agent. Write the customer's reply: two sentences.",
        messages=[{"role": "user", "content": f"Handoff:\n{json.dumps(payload)}\n\n"
                   f"Decision from {decision['by']}: {decision['decision']}. "  # + decision
                   f"Note: {decision['note']}"}])
    return "".join(b.text for b in response.content if b.type == "text")


# Draft, validate and route the handoff, then simulate the human's decision.
if __name__ == "__main__":
    payload = draft_payload(TRANSCRIPT)  # Step 2: Claude drafts the payload
    print(json.dumps(payload, indent=2))
    # Step 3: a payload that fails validation never reaches a human.
    if problems := validate(payload, TRANSCRIPT):
        raise SystemExit("payload rejected:\n  " + "\n  ".join(problems))
    queue = QUEUES[payload["why_escalated"]["trigger"]]  # Step 4: ROUTING by trigger
    print(f"\nrouted to {queue} ({payload['priority']}): "
          f"{payload['decision_needed']}")
    # Step 5: the human decides (simulated here).
    decision = {"by": "j.moreau", "decision": "approved",
                "note": "Refund in full; the headlight model has a known defect."}
    print(f"\n{decision['by']} decided: {decision['decision']}")
    # Step 6: the agent picks up the resume plan for that decision.
    print(f"agent resumes -> {payload['resume']['if_approved']}")
    # Step 7: the agent writes the customer's reply.
    print(f"\nreply to customer: {resume(payload, decision)}")
