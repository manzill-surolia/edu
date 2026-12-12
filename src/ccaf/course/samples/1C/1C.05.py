"""1C.05 · Handoff Protocols and Continuity Across Agents

Problem: When one agent passes work to another, the receiver doesn't share the
sender's context. A loose handoff loses the decisions made, the open questions and
the errors, and a half-finished or failed handoff can be accepted without a word,
so the next agent carries on from a state that isn't safe to continue from.

Solution: An intake agent ends its work with a structured handoff packet for a
resolver agent (code adds the ids and routing). The resolver checks the packet in
code and replies ACK or NACK; after a NACK the sender gets one chance to repair
it, and a second NACK raises the failure instead of guessing. The resolver works
from the packet alone, and a trace links each packet to its parent.

Flow:
  Handoff: intake writes packet -> code adds ids, routing -> resolver validates -> NACK? repair once ↺
  Resolve: ACK -> resolver works from the packet alone -> print trace and answer
  Refuse:  second NACK -> raise the failure upward

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: itertools numbers the handoffs; json reads and prints packets.
import itertools
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model both agents use, its client, and a counter for handoff ids.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
ids = itertools.count(1)  # h-1, h-2, ... one per packet

# The part of the packet the sending agent writes. Ids and routing are set in code.
PACKET_SCHEMA = {
    "type": "object",
    "properties": {  # what the sender fills in
        "status":{"type": "string", "enum": ["complete", "partial", "failed"]},
        "state_summary": {"type": "string"},  # where things stand
        "decisions_made": {"type": "array", "items": {"type": "string"}},  # settled
        "open_questions": {"type": "array", "items": {"type": "string"}},  # unclear
        "next_action": {"type": "string"},  # what the receiver should do next
        "errors": {"type": "array", "items": {"type": "string"}},  # never hidden
    },
    "required": ["status", "state_summary", "decisions_made", "open_questions",  # all
                 "next_action", "errors"],
    "additionalProperties": False,
}
# Fields the receiver insists on before it ACKs a packet.
REQUIRED = ("handoff_id", "from_agent", "to_agent", "status", "state_summary",
            "next_action")
# The intake agent's instructions: what to record, and when to say partial or failed.
INTAKE_SYSTEM = (  # one string, joined from these lines
    "You are the intake agent of a research desk. Turn the client's request into a "
    "handoff for the resolver, who writes the deliverable. Record the scope, audience "
    "and format you decided on, anything still unclear, and every problem in errors. "
    "Use status partial if something is missing, failed if the work cannot be done."  # status
)


# One model call: structured output for packets, plain text for the deliverable.
def ask(system: str, messages: list[dict], schema: dict | None = None) -> str:
    extra = {}  # extra request parameters
    if schema:  # structured output for packets, plain text for the deliverable
        extra["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    response = client.messages.create(model=MODEL, max_tokens=16000, system=system,
                                      messages=messages, **extra)  # extra: the schema
    # A cut-off reply would be a broken packet or a partial answer, so stop here.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return "".join(b.text for b in response.content if b.type == "text")  # text only


# Steps 1-2: the intake agent writes the packet body; code adds the envelope.
def emit_packet(messages: list[dict], parent_id: str | None) -> dict:
    """The intake agent's last act: a packet. Its envelope comes from code."""
    body = json.loads(ask(INTAKE_SYSTEM, messages, PACKET_SCHEMA))  # Step 1: the body
    messages.append({"role": "assistant", "content": json.dumps(body)})  # for a repair
    # Step 2: ids and routing come from code, so the model can't get them wrong.
    return {"handoff_id": f"h-{next(ids)}", "parent_handoff_id": parent_id,
            "from_agent": "intake", "to_agent": "resolver", **body}


# Step 3: the receiver checks the packet in code before it accepts any of it.
def validate(packet: dict) -> tuple[bool, str]:
    """The receiver's gate: ACK only a packet it can safely continue from."""
    missing = [field for field in REQUIRED if not packet.get(field)]  # empty = missing
    if missing:
        return False, f"missing required fields: {', '.join(missing)}"
    # A failed sender has left nothing to continue from: NACK with its errors.
    if packet["status"] == "failed":
        return False, "sender failed: " + ("; ".join(packet["errors"]) or "no reason")
    # ERROR PROPAGATION: partial work must say what went wrong, not swallow it.
    if packet["status"] == "partial" and not packet["errors"]:
        return False, "status is partial but errors is empty"
    return True, "ok"  # ACK


# Steps 5-6: the resolver acts on the packet, and only the packet.
def resolve(packet: dict) -> str:
    # CONTINUITY: the resolver starts fresh. Its prompt is built only from the
    # packet, never from the intake agent's transcript.
    brief = "\n".join([
        f"State: {packet['state_summary']}",  # where things stand
        "Decisions made: " + ("; ".join(packet["decisions_made"]) or "none"),
        "Open questions: " + ("; ".join(packet["open_questions"]) or "none"),
        "Upstream errors: " + ("; ".join(packet["errors"]) or "none"),  # passed on
        f"Next action: {packet['next_action']}",
    ])
    # Step 6: a fresh call whose only input is the brief built from the packet.
    return ask("You are the resolver. Carry out the next action using only this "
               "handoff. Flag any open questions and upstream errors in your answer.",
               [{"role": "user", "content": brief}])


# The handoff protocol: packet, gate, one repair, then resolve or refuse.
def run(request: str) -> None:
    messages = [{"role": "user", "content": request}]  # the intake agent's conversation
    trace, parent, ok, reason = [], None, False, ""  # the packet chain, last verdict
    for _ in range(2):  # the first packet plus one repair
        packet = emit_packet(messages, parent)  # Steps 1-2
        ok, reason = validate(packet)  # Step 3: ACK or NACK
        trace.append((packet, "ACK" if ok else f"NACK ({reason})"))
        if ok:
            break  # Step 5: ACK, so hand over to the resolver
        # Step 4: NACK. The repair links to the refused packet and says what was wrong.
        parent = packet["handoff_id"]
        messages.append({"role": "user", "content": f"NACK: {reason}. "
                         "Send a corrected handoff packet."})  # ↺ back to step 1
    if ok:
        answer = resolve(packet)  # Steps 5-6
        # Log the delivery too, as the last hop in the chain.
        trace.append(({"handoff_id": f"h-{next(ids)}", "parent_handoff_id":
                       packet["handoff_id"], "from_agent": "resolver",
                       "to_agent": "client", "status": "complete"}, "delivered"))
    print("trace:")  # Step 7: every hop, linked to its parent
    for p, outcome in trace:
        print(f"  {p['handoff_id']} <- {p['parent_handoff_id'] or 'root':4} "
              f"{p['from_agent']} -> {p['to_agent']:8} {p['status']:8} {outcome}")
    if not ok:  # Steps 8-9: propagate the failure upward instead of guessing
        raise RuntimeError(f"handoff refused after one repair: {reason}")
    print(json.dumps(packet, indent=2))  # the packet the resolver accepted
    print("\n" + answer)  # the resolver's deliverable


# One client request goes in when the file is run directly.
if __name__ == "__main__":
    run("Compare the e-bike brands Voltra and Kettle for our spring buyer's guide. "
        "Readers are city commuters with a budget under 3,000 EUR.")
