"""
Topic 4.2 · Tool input schema design — parameters, enums, and constraints
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - One fact per parameter, named for what it is (order_id, not q). No free-text "query" that the backend
    has to parse.
  - Closed sets become enums; formats and ranges become format / pattern / minimum / maximum.
  - required lists what the tool cannot run without; additionalProperties: false stops invented fields.
  - strict: true makes the model's tool input match the schema exactly (needs additionalProperties: false
    and required). Validate anyway on your side: the schema is a contract, your code is the enforcer.

KEY IDEAS
  - Parameter descriptions are part of the prompt. Say the format and give an example value.
  - Prefer an enum to a boolean pile: status in [open, closed, all] beats include_open + include_closed.
  - Keep optional parameters few, and give defaults in the description ("defaults to 10").
  - Distractor: "accept one JSON string and parse it server-side". That moves validation out of the
    schema, where neither strict mode nor the model can see it.

RUN
  python input_schema_design.py          offline: validate good and bad inputs against both schemas
  python input_schema_design.py --live   send a request to Claude with the precise, strict tool
"""
import os
import re
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

# ---------------------------------------------------------------------------
# Loose schema: everything in one string. The model must guess a format and
# the backend must parse "order 1234 for jane@x.com, where is it?".
# ---------------------------------------------------------------------------
LOOSE = {
    "name": "lookup",
    "description": "Look things up about orders.",
    "input_schema": {"type": "object", "properties": {"q": {"type": "string"}}},
}

# ---------------------------------------------------------------------------
# Precise schema. Read it field by field:
#   order_id    pattern pins the format; the description repeats it with an
#               example, because the model reads descriptions, not regexes.
#   email       format: email documents intent.
#   fields      an enum ARRAY: the model can only ask for what exists.
#   max_events  an integer with a range and a stated default.
#   strict      the API guarantees the input matches this schema when
#               stop_reason is "tool_use" (requires the two lines below it).
# ---------------------------------------------------------------------------
PRECISE = {
    "name": "find_order",
    "description": (
        "Get one order's status and shipping events. Use it when the user gives an order number. "
        "Returns status, carrier and the latest events, newest first."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "order_id": {"type": "string", "pattern": "^ORD-[0-9]{6}$",
                         "description": "Order number, e.g. ORD-004211. Upper case, 6 digits."},
            "email": {"type": "string", "format": "email",
                      "description": "Email on the order, used to confirm ownership."},
            "fields": {"type": "array",
                       "items": {"type": "string", "enum": ["status", "carrier", "events", "items"]},
                       "description": "Which parts of the order to return."},
            "max_events": {"type": "integer", "minimum": 1, "maximum": 50,
                           "description": "How many shipping events to return. Use 10 unless asked."},
        },
        "required": ["order_id", "email", "fields", "max_events"],
        "additionalProperties": False,
    },
}

# ---------------------------------------------------------------------------
# A small validator for the subset of JSON Schema used above. In production use
# the `jsonschema` package; this one keeps the demo dependency-free. The point:
# validate before acting, even with strict mode, because a schema can't check
# "does this order belong to this email".
# ---------------------------------------------------------------------------
def validate(schema: dict, data: dict) -> list[str]:
    errs = []
    props = schema.get("properties", {})
    for r in schema.get("required", []):
        if r not in data:
            errs.append(f"missing required '{r}'")
    if schema.get("additionalProperties") is False:
        errs += [f"unexpected field '{k}'" for k in data if k not in props]
    for k, v in data.items():
        p = props.get(k)
        if not p:
            continue
        t = p.get("type")
        if t == "string" and not isinstance(v, str):
            errs.append(f"{k}: expected string")
        elif t == "integer" and not (isinstance(v, int) and not isinstance(v, bool)):
            errs.append(f"{k}: expected integer")
        elif t == "array" and not isinstance(v, list):
            errs.append(f"{k}: expected array")
        if isinstance(v, str) and "pattern" in p and not re.fullmatch(p["pattern"], v):
            errs.append(f"{k}: '{v}' does not match {p['pattern']}")
        if isinstance(v, str) and p.get("format") == "email" and "@" not in v:
            errs.append(f"{k}: not an email")
        if isinstance(v, int) and not p.get("minimum", v) <= v <= p.get("maximum", v):
            errs.append(f"{k}: {v} out of range")
        if isinstance(v, list) and "enum" in p.get("items", {}):
            errs += [f"{k}: '{x}' not one of {p['items']['enum']}" for x in v if x not in p["items"]["enum"]]
    return errs


CASES = {
    "good": {"order_id": "ORD-004211", "email": "jane@example.com", "fields": ["status", "events"], "max_events": 10},
    "wrong format": {"order_id": "4211", "email": "jane@example.com", "fields": ["status"], "max_events": 10},
    "invented field + bad enum": {"order_id": "ORD-004211", "email": "jane@example.com",
                                  "fields": ["refund"], "max_events": 10, "priority": "high"},
    "out of range, missing email": {"order_id": "ORD-004211", "fields": ["status"], "max_events": 500},
}


def live() -> None:
    import anthropic

    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL, max_tokens=1024, tools=[PRECISE],
        messages=[{"role": "user", "content": "Where is order ord-4211? My email is jane@example.com."}],
    )
    # Only trust tool input when stop_reason is tool_use (not max_tokens / schema_enforcement_failed).
    if resp.stop_reason != "tool_use":
        print("no tool call:", resp.stop_reason)
        return
    for b in resp.content:
        if b.type == "tool_use":
            print("input:", b.input, "| validation:", validate(PRECISE["input_schema"], b.input) or "OK")


if __name__ == "__main__":
    if "--live" in sys.argv:
        live()
    else:
        print("Loose schema accepts anything, so it validates nothing:")
        print("  ", validate(LOOSE["input_schema"], {"q": "order 4211 for jane, where is it??"}) or "OK (and useless)")
        print("\nPrecise schema:")
        for name, data in CASES.items():
            print(f"  {name:28} -> {validate(PRECISE['input_schema'], data) or 'OK'}")
