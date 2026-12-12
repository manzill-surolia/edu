"""4C.01 · JSON Mode and Schema-Constrained Output

Problem: A support email has to be classified, and its order id and SKU
extracted, so the ticket can be routed. Asking for JSON in the prompt needs
defensive parsing and can still fail: the reply may come wrapped in a code
fence, may not parse, or may parse with the wrong keys or an unknown category.
A guessed id is worse than none, because it sends the agent to the wrong order.

Solution: Extract the same email three ways. Prompt-only JSON is parsed
defensively. output_config.format uses constrained decoding, so the reply
matches the JSON schema; messages.parse adds a pydantic model that validates the
reply and normalises the enum's casing. Each path checks stop_reason first, then
the ticket is routed on its enum field with a plain lookup.

Flow:
  Prompt only: ask for JSON -> check stop_reason -> strip fences, parse -> check keys and enum
  Schema:      output_config.format -> check stop_reason -> parse the JSON
  Pydantic:    messages.parse -> check stop_reason -> validated Ticket
  Route:       category enum -> look up the queue

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the replies; Literal spells out the closed set of categories.
import json
from typing import Literal

# The Anthropic SDK, its Message type, and pydantic for the third, validated path.
import anthropic
from anthropic.types import Message
from pydantic import BaseModel, ValidationError, field_validator

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The input: one support email that names an order id and a SKU and asks for money back.
EMAIL = """From: dana@example.com
Subject: Order A-1001 arrived damaged

Hi, both SKU-7 lamp shades from order A-1001 arrived cracked. I would like my money
back rather than a replacement. Thanks, Dana"""  # expected: refund, A-1001, SKU-7

# The task all three paths share. null for a missing id beats a guess: ids get looked up.
TASK = ("Classify this support email and extract the order id and SKU it mentions. "
        "Use null for an id the email does not mention; the ticket system looks ids "
        f"up, so a guessed one sends the agent to the wrong order.\n\n<email>\n{EMAIL}"
        "\n</email>")  # the email sits inside tags, so it reads as data

# Category -> queue. The keys are also the closed set the model must choose from.
ROUTES = {"refund": "refunds queue", "shipping": "logistics queue",
          "product_question": "product team", "other": "general inbox"}
CATEGORIES = list(ROUTES)  # the categories, defined in one place

# The JSON schema for output_config.format: the reply is decoded to fit this.
SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": CATEGORIES},  # one of the four routes
        "order_id": {"type": ["string", "null"], "description": "e.g. A-1001"},  # or null
        "sku": {"type": ["string", "null"], "description": "e.g. SKU-7"},  # or null
        "summary": {"type": "string", "description": "One sentence for the agent."},
    },
    "required": ["category", "order_id", "sku", "summary"],  # every key, every time
    "additionalProperties": False,  # and no other keys
}


# The same shape as a pydantic model, for messages.parse.
class Ticket(BaseModel):
    category: Literal["refund", "shipping", "product_question", "other"]  # the enum
    order_id: str | None  # None when the email names no order
    sku: str | None
    summary: str

    # Runs before the Literal check, so "Refund" still validates as "refund".
    @field_validator("category", mode="before")
    @classmethod
    def lower(cls, value: object) -> object:
        # ENUM CASING: the API may vary the capitalisation, so normalise first.
        return value.lower() if isinstance(value, str) else value


# Steps 2, 6 and 9: every path asks this before it trusts the output.
def usable(response: Message) -> bool:
    # CHECK STOP_REASON FIRST: after a refusal or max_tokens the output may not
    # match the schema, so it must not be parsed as if it did.
    if response.stop_reason == "refusal":
        # stop_details says why Claude refused, when the API provides it.
        category = response.stop_details.category if response.stop_details else None
        print(f"    refused ({category}): nothing to parse")
        return False
    # Cut off mid-reply: the JSON may stop halfway through an object.
    if response.stop_reason == "max_tokens":
        print("    cut off at max_tokens: the JSON may be incomplete")
        return False
    return True  # a normal end: the output can be parsed


# Joins a reply's text blocks into one string: the JSON, on these paths.
def text_of(response: Message) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


# ---------------------------------------------------------------- 1. prompt only
# PROMPT-ONLY JSON (steps 1-4): the prompt asks for JSON, but nothing enforces it.
def prompt_only() -> dict | None:
    # Step 1: ask for JSON in the prompt only. Nothing enforces the shape, so the
    # code below has to parse defensively.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, output_config={"effort": "low"},  # a simple task
        messages=[{"role": "user", "content": TASK + "\n\nReply with only a JSON "
                   f"object with the keys category (one of {', '.join(CATEGORIES)}), "
                   "order_id, sku and summary."}],  # the shape, described in words
    )
    # Step 2: a refused or cut-off reply is not parsed at all.
    if not usable(response):
        return None
    # Step 3: strip a code fence if there is one, then try to parse.
    text = text_of(response).strip()
    if text.startswith("```"):  # a common wrapper: ```json ... ```
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)  # raises on prose or broken JSON
    except json.JSONDecodeError:
        # Not JSON at all: show the start of it and give up on this path.
        print(f"    not valid JSON: {text[:40]!r}")
        return None
    # Step 4: valid JSON is not the right shape yet: the keys and the enum need
    # checking too.
    if not isinstance(data, dict) or str(data.get("category")).lower() not in ROUTES:
        print(f"    JSON, but not the expected shape: {data!r:.60}")
        return None
    return data  # parsed and checked by hand


# ---------------------------------------------------------------- 2. output_config.format
# CONSTRAINED DECODING (steps 5-7): the reply can only be JSON that matches SCHEMA.
def with_schema() -> dict | None:
    # Step 5: send SCHEMA as output_config.format; decoding keeps the reply inside it.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": TASK}],
        output_config={"effort": "low",
                       "format": {"type": "json_schema", "schema": SCHEMA}},  # the schema
    )
    # Steps 6-7: check stop_reason, then parse. After a normal end the JSON is valid.
    return json.loads(text_of(response)) if usable(response) else None


# ---------------------------------------------------------------- 3. messages.parse
# PYDANTIC (steps 8-10): the SDK builds the schema from Ticket and validates the reply.
def with_pydantic() -> dict | None:
    try:
        # Step 8: messages.parse sends Ticket as the output format and parses the reply.
        response = client.messages.parse(
            model=MODEL, max_tokens=16000, output_config={"effort": "low"},
            messages=[{"role": "user", "content": TASK}], output_format=Ticket,  # the model
        )
    except ValidationError as exc:
        # parse() validates before it returns: a truncated reply fails here.
        print(f"    did not validate: {exc.errors()[0]['msg'][:50]}")
        return None
    # Step 9: check stop_reason too; parsed_output is None when nothing parsed.
    if not usable(response) or response.parsed_output is None:
        return None
    return response.parsed_output.model_dump()  # Step 10: the validated Ticket, as a dict


# Run all three paths on the same email, then route each usable result.
if __name__ == "__main__":
    # Each path: a name for the printout and a function that returns a dict or None.
    for name, extract in (("prompt only", prompt_only),
                          ("output_config.format", with_schema),
                          ("messages.parse", with_pydantic)):
        print(f"{name}:")  # a heading for this path's output
        ticket = extract()
        # No usable result: a person triages this ticket instead.
        if ticket is None:
            print("    no usable result: send the ticket to manual triage")
            continue
        # Steps 11-12 (DOWNSTREAM INTEGRATION): the enum is a closed set, so routing
        # is a dictionary lookup.
        queue = ROUTES[ticket["category"].lower()]
        print(f"    {ticket['category']} -> {queue}  (order {ticket.get('order_id')}, "
              f"sku {ticket.get('sku')})")
