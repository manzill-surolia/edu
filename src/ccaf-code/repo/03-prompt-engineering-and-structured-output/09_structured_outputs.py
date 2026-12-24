"""
Constrains Claude's reply to a JSON schema and checks it.

  - output_config with a json_schema, or messages.parse() with a model.
  - Required fields, enums for closed sets, null for "not present".
  - stop_reason is checked before the output is trusted.

Run:
  python 09_structured_outputs.py --offline   validates scripted replies
                                              against the schema
  python 09_structured_outputs.py
"""
import json
import os
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

EMAIL = """Subject: Order A-1001 arrived damaged
Both SKU-7 lamp shades arrived cracked. I'd like my money back, not a replacement."""

# ---------------------------------------------------------------------------
# The schema. Its design choices:
#   - category is an enum: routing code can switch on it with no fuzzy match;
#   - order_id is ["string", "null"]: the model is told to use null rather
#     than invent an id, because ids get looked up and a wrong one is worse
#     than none;
#   - every property is required and additionalProperties is false, so the
#     object always has the same keys and nothing extra.
# ---------------------------------------------------------------------------
SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["refund", "replacement", "question", "other"]},
        "order_id": {"type": ["string", "null"]},
        "skus": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["category", "order_id", "skus", "summary"],
    "additionalProperties": False,
}

PROMPT = (f"<email>\n{EMAIL}\n</email>\n\nClassify the email and extract the order id and SKUs. "
          "Use null for an order id the email does not state.")


def request_with_schema() -> dict:
    return {
        "model": MODEL,
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": PROMPT}],
        "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
    }


def validate(obj: dict) -> list[str]:
    # -----------------------------------------------------------------------
    # A tiny offline validator so the demo needs no extra packages. In real
    # code, messages.parse + pydantic does this for you. The point: even with
    # a schema-constrained reply you still apply BUSINESS checks the schema
    # cannot express (an order id format, a SKU that must exist).
    # -----------------------------------------------------------------------
    errors = []
    for key in SCHEMA["required"]:
        if key not in obj:
            errors.append(f"missing {key}")
    extra = set(obj) - set(SCHEMA["properties"])
    if extra:
        errors.append(f"unexpected keys {sorted(extra)}")
    if obj.get("category") not in SCHEMA["properties"]["category"]["enum"]:
        errors.append(f"bad category {obj.get('category')!r}")
    oid = obj.get("order_id")
    if oid is not None and not str(oid).startswith("A-"):
        errors.append(f"order id {oid!r} does not look like A-####")
    return errors


def use_reply(stop_reason: str, text: str) -> dict | None:
    # -----------------------------------------------------------------------
    # Check stop_reason FIRST. Only "end_turn" means a complete object.
    # -----------------------------------------------------------------------
    if stop_reason != "end_turn":
        print(f"  no usable output ({stop_reason}); retry or escalate")
        return None
    obj = json.loads(text)
    problems = validate(obj)
    print("  valid" if not problems else f"  business-rule problems: {problems}")
    return obj


def with_pydantic(client):
    # -----------------------------------------------------------------------
    # The recommended SDK path: parse() derives the schema from the model,
    # constrains the output, and returns a validated object.
    # -----------------------------------------------------------------------
    from typing import Literal, Optional

    from pydantic import BaseModel

    class Ticket(BaseModel):
        category: Literal["refund", "replacement", "question", "other"]
        order_id: Optional[str]
        skus: list[str]
        summary: str

    resp = client.messages.parse(model=MODEL, max_tokens=1024,
                                 messages=[{"role": "user", "content": PROMPT}],
                                 output_format=Ticket)
    if resp.stop_reason != "end_turn":
        return None
    return resp.parsed_output


def main() -> None:
    offline = "--offline" in sys.argv or not os.environ.get("ANTHROPIC_API_KEY")
    if offline:
        print("scripted good reply:")
        use_reply("end_turn", '{"category":"refund","order_id":"A-1001","skus":["SKU-7"],"summary":"Damaged shades"}')
        print("scripted cut-off reply:")
        use_reply("max_tokens", '{"category":"ref')
        print("scripted schema-valid but wrong id:")
        use_reply("end_turn", '{"category":"refund","order_id":"1001","skus":[],"summary":"x"}')
        return

    import anthropic

    client = anthropic.Anthropic()
    resp = client.messages.create(**request_with_schema())
    text = next((b.text for b in reversed(resp.content) if b.type == "text"), "")
    print("raw schema path:", use_reply(resp.stop_reason, text))
    print("pydantic path:", with_pydantic(client))


if __name__ == "__main__":
    main()
