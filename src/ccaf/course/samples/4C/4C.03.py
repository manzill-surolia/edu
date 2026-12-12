"""4C.03 · Structured Outputs Limits

Problem: Structured outputs enforce only a subset of JSON Schema, within
per-request budgets. A refund schema written without the limits in mind
(numeric and length bounds, maxItems, minItems above 1, an unsupported format, a
recursive $ref, no additionalProperties: false) won't work as written, a schema
over a budget or too complex to compile within 180 s fails with a 400, pydantic
constraints the API can't enforce could quietly go missing, and a reply that
stops early may not match the schema at all.

Solution: A linter for the JSON Schema subset that structured outputs enforce
follows $ref into $defs, flags cycles and unsupported keywords and formats, and
counts the documented budgets. It runs on the bad schema and on a fixed one with
the same intent ($defs, $ref, anyOf), where limits move into descriptions and
the recursive thread becomes a list. Then transform_schema shows how pydantic
constraints move into descriptions while pydantic still enforces them on the
client, and a live call shows the compile cost and checks for early stops.

Flow:
  Lint:      BAD and FIXED -> resolve $ref -> flag the unsupported -> count budgets -> list problems
  Transform: Refund model -> transform_schema -> bounds into descriptions -> pydantic still checks
  Live:      first call compiles -> second call reuses it -> check stop_reason -> parse the JSON

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json prints schemas, os checks for a key, time measures compile cost.
import json
import os
import time

# The Anthropic SDK (which also provides transform_schema), and pydantic for Refund.
import anthropic
from pydantic import BaseModel, Field, ValidationError

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The string formats structured outputs support; any other "format" is rejected.
FORMATS = {"date-time", "time", "date", "duration", "email", "hostname", "uri",
           "ipv4", "ipv6", "uuid"}
# Keywords outside the supported subset: numeric and length bounds, maxItems, oneOf.
UNSUPPORTED = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
               "multipleOf", "minLength", "maxLength", "maxItems", "oneOf"}
# BUDGETS per request, summed over every strict tool schema and the output schema.
LIMITS = {"strict tools": 20, "optional": 24, "union-typed": 16}


# Steps 2-5: checks schemas against the supported subset and the budgets. Returns the
# problems found and how much of each budget the schemas use.
def lint(schemas: list[dict], tools: int = 0) -> tuple[list[str], dict[str, int]]:
    problems: list[str] = []  # one line per problem, with its path in the schema
    count = {"strict tools": tools, "optional": 0, "union-typed": 0}  # budget use

    # walk() checks one node, then recurses into its children; path says where it is.
    def walk(node: dict, root: dict, path: str, refs: tuple[str, ...]) -> None:
        # Step 2: a $ref is replaced by the definition it points to.
        ref = node.get("$ref")
        if ref:  # REFERENCES: follow $ref into $defs, but not round a cycle
            if ref in refs:  # already on this path: the schema is recursive
                problems.append(f"{path}: recursive {ref}")
            else:
                walk(root["$defs"][ref.rsplit("/", 1)[-1]], root, path, (*refs, ref))
            return  # the definition was walked in place of this node
        # Step 3: keywords and values outside the supported subset.
        for key in sorted(UNSUPPORTED & node.keys()):
            problems.append(f"{path}: {key} not supported")
        if node.get("minItems", 0) > 1:  # only 0 or 1 is allowed
            problems.append(f"{path}: minItems {node['minItems']} (only 0 or 1)")
        if "format" in node and node["format"] not in FORMATS:  # unknown string format
            problems.append(f"{path}: format {node['format']!r} not supported")
        # Step 4: a union (anyOf, or a list of types) spends the union-typed budget.
        if "anyOf" in node or isinstance(node.get("type"), list):
            count["union-typed"] += 1  # counted at each use; the API's count decides
        for key in ("anyOf", "allOf"):  # COMPOSITION
            for i, sub in enumerate(node.get(key, [])):  # walk each branch
                walk(sub, root, f"{path}.{key}[{i}]", refs)
        # Objects must forbid extra keys.
        if node.get("type") == "object":
            if node.get("additionalProperties") is not False:
                problems.append(f"{path}: needs additionalProperties: false")
            # Step 4: each property that isn't required spends the optional budget.
            props = node.get("properties", {})
            count["optional"] += len(props.keys() - set(node.get("required", [])))
            for name, sub in props.items():  # walk each property
                walk(sub, root, f"{path}.{name}", refs)
        # Arrays: walk the item schema.
        if "items" in node:
            walk(node["items"], root, f"{path}[]", refs)

    # Walk every schema from its own root, so its $refs resolve against its $defs.
    for schema in schemas:
        walk(schema, schema, "$", ())
    # Step 5: list the problems, plus every budget that went over its limit.
    problems += [f"{used} {name}, limit {LIMITS[name]}"
                 for name, used in count.items() if used > LIMITS[name]]
    return problems, count


# Builds a closed object schema where every property is required.
def obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props),
            "additionalProperties": False}


# A refund request written without the limits in mind: the linter flags most of it.
BAD = {
    "type": "object", "required": ["order_id", "amount"],  # no additionalProperties
    "properties": {
        "order_id": {"type": "string", "minLength": 6, "maxLength": 6},  # length bounds
        "amount": {"type": "number", "minimum": 0, "maximum": 500},  # numeric bounds
        "photos": {"type": "array", "items": {"type": "string", "format": "uri"},
                   "minItems": 2, "maxItems": 5},  # minItems > 1, and maxItems
        "phone": {"type": "string", "format": "phone"},  # not a supported format
        "thread": {"$ref": "#/$defs/note"},  # a note that holds a reply...
    },
    "$defs": {"note": {"type": "object", "properties": {
        "text": {"type": "string"}, "reply": {"$ref": "#/$defs/note"}}}},  # ...recursive
}
# The same intent within the limits: bounds move into descriptions, the thread becomes
# a list.
FIXED = {
    **obj({
        "order_id": {"type": "string", "pattern": "^A-[0-9]{4}$"},  # pattern is allowed
        "amount": {"type": "number", "description": "EUR, from 0 to 500."},  # in words
        "photos": {"type": "array", "items": {"type": "string", "format": "uri"},
                   "minItems": 1, "description": "Up to 5 photo URLs."},  # minItems 1
        "contact": {"anyOf": [obj({"email": {"type": "string", "format": "email"}}),
                              obj({"phone": {"type": "string"}})]},  # email or phone
        "thread": {"type": "array", "items": {"$ref": "#/$defs/note"}},  # flat list
    }),
    "$defs": {"note": obj({"text": {"type": "string"},
                           "from_customer": {"type": "boolean"}})},  # no self-reference
}


# Step 6: a pydantic model with constraints the API can't enforce as written.
class Refund(BaseModel):
    order_id: str = Field(pattern=r"^A-[0-9]{4}$")
    quantity: int = Field(ge=1, le=10)  # numeric bounds
    note: str = Field(max_length=200)  # a length bound


# Steps 7-9: shows what transform_schema sends for Refund, and that pydantic still checks.
def show_transform() -> None:
    # Step 7: transform_schema(json_schema: type[BaseModel] | dict) -> dict, used by
    # parse(), moves unsupported constraints (in SDK 1.11 also pattern) into the
    # description.
    for name, prop in anthropic.transform_schema(Refund)["properties"].items():
        print(f"  {name}: {json.dumps(prop)}")  # Step 8: constraints now in descriptions
    try:  # Step 9 (CLIENT-SIDE): pydantic still enforces what the API was not sent
        Refund.model_validate({"order_id": "A-1001", "quantity": 12, "note": "ok"})
    except ValidationError as exc:
        print("  quantity=12 -> ValidationError:", exc.errors()[0]["msg"])


# Steps 12-13: one timed extraction with FIXED; its output is used only after a normal end.
def timed_extract(label: str, email: str) -> None:
    # Over a budget, or not compiled within the 180 s timeout: BadRequestError 400
    # "Schema is too complex for compilation." Flatten the schema or split it.
    start = time.perf_counter()  # the timer includes compiling the schema, if needed
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        output_config={"effort": "low",
                       "format": {"type": "json_schema", "schema": FIXED}},  # linted
        messages=[{"role": "user", "content": "Extract this refund request:"
                   f"\n<email>\n{email}\n</email>"}],  # the email, inside tags as data
    )
    seconds = time.perf_counter() - start
    # Step 12 (EARLY STOPS): after a refusal or max_tokens the output may not match FIXED.
    if response.stop_reason in ("refusal", "max_tokens"):
        print(f"{label}: {seconds:5.1f}s  {response.stop_reason}, output not used")
        return
    # Step 13: a normal end, so the text is JSON that matches FIXED.
    data = json.loads("".join(b.text for b in response.content if b.type == "text"))
    print(f"{label}: {seconds:5.1f}s  {json.dumps(data)[:70]}")


# Lint both schemas, show the transform, then make the live calls if a key is set.
if __name__ == "__main__":
    # Step 1: lint BAD, then FIXED, and list what each one gets wrong.
    for name, schema in (("BAD", BAD), ("FIXED", FIXED)):
        problems, count = lint([schema])  # steps 2-5 happen inside lint()
        print(f"{name}: {len(problems)} problems, budget use {count}")
        print("".join(f"  - {problem}\n" for problem in problems), end="")
    # Steps 6-9: what the SDK does to the pydantic model's constraints.
    print("transform_schema(Refund):")
    show_transform()
    # The rest needs the API: without a key, stop after the offline part.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Set ANTHROPIC_API_KEY to make the live call.")
        raise SystemExit
    # A refund email that fits FIXED: order id, amount, a photo URL and an email address.
    email = ("Order A-1001: both SKU-7 shades arrived cracked, please refund EUR 25. "
             "Photo: https://example.com/p/1.jpg - dana@example.com")
    # COMPILE COST: a new schema is compiled into a grammar once and cached for
    # 24 h, so the second identical request skips that step.
    timed_extract("first call ", email)  # Step 10: compiles the grammar
    timed_extract("second call", email)  # Step 11: reuses the cached grammar
