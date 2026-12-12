"""4B.05 · Steering Model Output

Problem: A customer asks about a late order. The reply has to keep the right tone and
scope, come back in a shape code can read, and carry exact arguments when the case
is escalated, and a customer may later ask for shorter replies. Prefill used to force
some of this, but on Opus 5.5 a request whose last message is the assistant's returns
400, and so does a forced tool_choice.

Solution: Steer one task, a customer asking about a late order, three ways: the
system prompt sets tone and scope, structured outputs fix the shape of the reply, and
a strict tool fixes the arguments of an escalation (tool_choice stays auto, and code
checks that the call happened). A mid-conversation system message then changes the
tone for later turns without touching the system prompt.

Flow:
  Tone:        system prompt sets tone and scope -> plain reply
  Shape:       JSON schema with an enum -> parsed dict
  Escalate:    strict tool, auto choice -> check the call happened
  Later turns: first reply -> system message after the user turn -> shorter reply

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the structured reply.
import json

# The Anthropic SDK: the client, plus the Message type for the return annotations.
import anthropic
from anthropic.types import Message

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Step 1: SYSTEM PROMPT STEERING: tone and scope, each with its reason, then the order
# record and the policy in tags.
SYSTEM = """You answer customers of a small online shop about their orders.
Respond directly without preamble: customers read replies on their phones and want the
answer first. Keep the tone calm and plain, with no exclamation marks or sales
language, because a customer whose order is late is already annoyed.
You can help with order status, delivery dates, returns and refunds under the policy
below. Compensation beyond the policy, legal questions and other shops' products are
out of scope, because only a person on the team can decide those: say so and offer to
pass the case on.

<order id="A-1001">SKU-7 x2, ordered 2026-09-20, promised by 2026-09-30, backordered,
restock expected 2026-10-14</order>
<policy>A late order can be cancelled for a full refund at any time before it
ships.</policy>"""
# Appended to the system prompt only in the escalation call, where the tool is offered.
ESCALATION_RULE = "\n\nTo pass a case on, use the escalate_to_human tool."

# PREFILL IS GONE: a request whose last message is the assistant's returns 400 on
# Opus 5.5. What each old use of prefill becomes:
#   force JSON (prefill "{")    -> structured outputs (answer_structured below)
#   force a label ("Category:") -> an enum in the output schema
#   skip the preamble           -> a system line: "Respond directly without preamble."
#   continue a cut-off answer   -> put the partial answer in the user turn and ask
#                                  Claude to continue from where it stops

# Step 3: the shape of every structured reply: the text, a flag and a category.
REPLY = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},  # the text for the customer
        "needs_human": {"type": "boolean"},  # code can route on this
        "category": {"type": "string",  # an enum replaces a prefilled label
                     "enum": ["delivery", "refund", "return", "out_of_scope"]},
    },
    "required": ["reply", "needs_human", "category"],  # every field, every time
    "additionalProperties": False,
}
# Step 5: the escalation tool. Strict, so its arguments always match the schema.
ESCALATE = {
    "name": "escalate_to_human",  # named in ESCALATION_RULE
    "description": "Pass the case to a person on the support team. Use it when the "
                   "customer asks for something only a person can approve, such as "
                   "compensation beyond the policy.",  # when to call it
    "strict": True,  # STRICT TOOL USE: the arguments always match the schema
    "input_schema": {
        "type": "object",
        "properties": {
            "order_id": {"type": "string"},  # which order
            "reason": {"type": "string", "enum": ["compensation", "legal", "other"]},
            "summary": {"type": "string"},  # a short note for the person taking over
        },
        "required": ["order_id", "reason", "summary"],  # all three, always
        "additionalProperties": False,
    },
}

# Two customer messages: a status question in scope, and a demand only a person can grant.
QUESTION = "Where is my order A-1001? It was supposed to be here by September 30."
DEMAND = "A-1001 is two weeks late. Give me 30 EUR off or I'll dispute the payment."


# One call with the system prompt; any extra options (schema, tools) pass through.
def create(messages: list[dict], system: str = SYSTEM, **options) -> Message:
    response = client.messages.create(model=MODEL, max_tokens=16000, system=system,
                                      messages=messages, **options)
    if response.stop_reason in ("max_tokens", "refusal"):  # a cut-off reply is unusable
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return response


# The text of a reply, without its thinking blocks.
def text(response: Message) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


# Steering the shape: the reply must match REPLY, so code can read its fields.
def answer_structured(question: str) -> dict:
    # Step 4: STRUCTURED OUTPUTS: the shape is guaranteed; the system prompt still
    # sets the tone.
    response = create([{"role": "user", "content": question}], output_config={
        "format": {"type": "json_schema", "schema": REPLY}})
    data = json.loads(text(response))  # parses every time: the schema guarantees it
    data["category"] = data["category"].lower()  # enum casing is not guaranteed
    return data


# Steering the arguments: offer the strict tool and check whether Claude called it.
def escalate(demand: str) -> dict | None:
    # Step 6: forced tool_choice returns 400 on Opus 5.5. Use auto (the default), name
    # the tool in the instructions, and check that the call happened.
    response = create([{"role": "user", "content": demand}],
                      system=SYSTEM + ESCALATION_RULE, tools=[ESCALATE])
    calls = [b for b in response.content
             if b.type == "tool_use" and b.name == "escalate_to_human"]  # the check
    # With a call, the app opens the ticket and returns a tool_result (loop: 1A.03).
    return calls[0].input if calls else None  # None: retry, or route it by hand


# Steering later turns: a system message mid-conversation changes the tone from there on.
def tone_change() -> tuple[str, str]:
    messages = [{"role": "user", "content": QUESTION}]
    first = create(messages)  # Step 7: the first reply, in the default tone
    messages += [{"role": "assistant", "content": first.content},  # keep the full turn
                 {"role": "user", "content": "OK. Can I still cancel it?"},
                 # Step 8: MID-CONVERSATION SYSTEM MESSAGE: appended after the user
                 # turn, so the top-level system prompt stays byte-identical (cache and
                 # thinking signatures intact) and the instruction applies from here on.
                 {"role": "system", "content": "This customer has asked for short "
                  "replies: two sentences at most from now on."}]
    return text(first), text(create(messages))  # Step 9: the next reply is shorter


# The three steering methods on the same order, then the tone change.
if __name__ == "__main__":
    # Step 2: the system prompt alone sets the tone and scope of a plain reply.
    print("1. System prompt, tone and scope:\n ", text(create(
        [{"role": "user", "content": QUESTION}])))
    print("2. Structured output, shape:\n ", answer_structured(QUESTION))  # Steps 3-4
    # Steps 5-6: the demand needs a person, so Claude should call the tool.
    print("3. Strict tool use, arguments:\n ", escalate(DEMAND)
          or "no escalate_to_human call: retry once, then route it by hand")
    before, after = tone_change()  # Steps 7-9
    print("4. Tone change for later turns:\n  turn 1:", before, "\n  turn 2:", after)
