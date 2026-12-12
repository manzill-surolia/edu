"""2A.04 · Required vs. Optional Parameters, Enums, and Constraints

Problem: A refund tool's input can be wrong in many ways: a missing required
field, a reason outside the allowed set, a number sent as a string, an unknown
key, an amount of 0 or above the order total, an over-long note. Strict mode
stops only some of these, so a schema you assume catches everything still lets a
bad refund through.

Solution: A refund tool schema with required and optional fields, an enum,
numeric bounds, a nullable optional field and defaults the server applies. A
hand-written validator runs a table of candidate inputs and prints which pass,
why each failure is rejected, and whether strict mode or only your own code would
have caught it; a passing input runs with the server's defaults filled in.

Flow:
  Schema:     required id + enum reason -> optional fields with defaults -> nullable note
  Each input: schema checks (strict) -> bounds + business rules (code) -> PASS or REJECT ↺
  On pass:    server fills in defaults -> print the call that runs

Run: python 2A.04.py (offline, standard library only).
"""

# Standard library: json prints each candidate; re checks the pattern rule.
import json
import re

# Stand-in order totals: a business rule caps each refund at its order's total.
ORDER_TOTALS = {"A-1001": 59.00, "A-1002": 24.50}

# The refund tool's input schema (steps 1-3).
REFUND_SCHEMA = {
    "type": "object",
    "properties": {
        # Step 1 (REQUIRED): the refund cannot happen without these.
        "order_id": {"type": "string", "pattern": "^A-[0-9]{4}$"},
        "reason": {"type": "string",  # ENUM: a closed set, not free text
                   "enum": ["damaged", "late", "wrong_item", "changed_mind"]},
        # Step 2 (OPTIONAL): each has a default the server fills in when it is missing.
        "amount": {"type": "number", "minimum": 0.01, "maximum": 500,  # BOUNDS
                   "description": "Defaults to the full order total."},
        "notify_customer": {"type": "boolean", "default": True},
        "note": {"type": ["string", "null"], "maxLength": 200},  # Step 3: NULLABLE
    },
    "required": ["order_id", "reason"],  # only these two must be sent
    "additionalProperties": False,  # unknown keys are rejected
}

# Strict mode (strict: true) enforces type (also type lists), required, enum,
# const, additionalProperties: false, formats such as date or email, and simple
# patterns. It does NOT support minimum, maximum, multipleOf, minLength, maxLength
# or maxItems: leave those out of a strict schema (say them in the description)
# and check them in code, as validate() does. Business rules, such as "no more
# than the order total", always live in code.

# JSON Schema type names -> the Python types a decoded JSON value can have.
TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool,
         "null": type(None), "object": dict}


# True if the value has the expected JSON type (or one of a list of types).
def type_ok(value: object, expected: str | list[str]) -> bool:
    names = expected if isinstance(expected, list) else [expected]  # always a list
    if isinstance(value, bool) and "boolean" not in names:
        return False  # True is an int in Python, but not a number in JSON
    return any(isinstance(value, TYPES[n]) for n in names)


# The hand-written validator: every rule in the schema plus the business rules,
# each error tagged with who would have caught it.
def validate(args: dict, schema: dict = REFUND_SCHEMA) -> list[tuple[str, str]]:
    """Returns (who catches it, error): "strict" when strict mode prevents it at
    generation time, "code" when only your own check can."""
    props, errors = schema["properties"], []
    # Step 4 (strict): every required field is present, and no unknown fields.
    errors += [("strict", f"missing required field {f!r}")
               for f in schema["required"] if f not in args]
    errors += [("strict", f"unknown field {f!r}") for f in args if f not in props]
    # Then each field the schema knows, rule by rule.
    for name, value in args.items():
        rule = props.get(name)
        if rule is None:
            continue  # already reported as an unknown field
        # Wrong type: the other checks would make no sense, so skip them.
        if not type_ok(value, rule["type"]):
            errors.append(("strict", f"{name}: expected {rule['type']}, got {value!r}"))
            continue
        # Enum: strict mode only lets Claude write one of the listed values.
        if "enum" in rule and value not in rule["enum"]:
            errors.append(("strict", f"{name}: {value!r} is not in {rule['enum']}"))
        # Pattern: strict mode supports simple patterns like the order id's.
        if "pattern" in rule and not re.search(rule["pattern"], value):
            errors.append(("strict", f"{name}: {value!r} doesn't match the pattern"))
        # Step 5 (code): strict mode doesn't support bounds, so only this check sees them.
        if "minimum" in rule and value < rule["minimum"]:
            errors.append(("code", f"{name}: {value} is below {rule['minimum']}"))
        if "maximum" in rule and value > rule["maximum"]:  # the upper bound
            errors.append(("code", f"{name}: {value} is above {rule['maximum']}"))
        # Lengths aren't supported either; a null note has no length to check.
        if "maxLength" in rule and value and len(value) > rule["maxLength"]:
            errors.append(("code", f"{name}: over {rule['maxLength']} characters"))
    # Step 5, continued (BUSINESS RULES): no schema keyword can express these.
    total = ORDER_TOTALS.get(args.get("order_id"))
    if not errors and total is None:  # only once the input itself is valid
        errors.append(("code", f"order_id: there is no order {args['order_id']}"))
    elif not errors and args.get("amount", 0) > total:  # no more than the order total
        errors.append(("code", f"amount: {args['amount']} is over the total {total}"))
    return errors


# Step 7: fills in the optional fields the model left out, as the server would.
def with_defaults(args: dict) -> dict:
    """DEFAULTS: the server fills optional fields; the model need not send them."""
    defaults = {"amount": ORDER_TOTALS[args["order_id"]], "notify_customer": True,
                "note": None}  # a full refund, the customer is told, no note
    return args | {k: v for k, v in defaults.items() if k not in args}  # sent values win


# The test table: inputs a model might send, one valid shape or one mistake each.
CANDIDATES = [
    {"order_id": "A-1001", "reason": "damaged"},                          # minimal, valid
    {"order_id": "A-1002", "reason": "late", "amount": 10, "note": None},  # optional + null
    {"order_id": "A-1001"},                                               # no reason
    {"order_id": "1001", "reason": "late"},                               # bad id pattern
    {"order_id": "A-1001", "reason": "broken"},                           # not in the enum
    {"order_id": "A-1001", "reason": "late", "amount": "20"},             # number as string
    {"order_id": "A-1001", "reason": "late", "notify_customer": 1},       # 1, not a boolean
    {"order_id": "A-1001", "reason": "late", "notify": True},             # unknown field
    {"order_id": "A-1001", "reason": "late", "amount": 0},                # below the minimum
    {"order_id": "A-1001", "reason": "late", "note": "x" * 250},          # note too long
    {"order_id": "A-1002", "reason": "late", "amount": 99.0},             # over the total
    {"order_id": "A-1009", "reason": "late"},                             # no such order
]

# Validate every candidate and print PASS or REJECT, with who catches each error.
if __name__ == "__main__":
    for args in CANDIDATES:
        errors = validate(args)  # Steps 4-5: schema rules, then bounds and business rules
        # Shorten the long note so each candidate fits on one line.
        shown = json.dumps(args if len(str(args)) < 70 else {**args, "note": "x..."})
        print(("PASS  " if not errors else "REJECT") + "  " + shown)  # Step 6
        # Each error, tagged [strict] or [code].
        for who, error in errors:
            print(f"        [{who:6}] {error}")
        # Steps 7-8: a valid input runs with the server's defaults filled in.
        if not errors:
            print(f"        runs as {json.dumps(with_defaults(args))}")
    print("\n[strict] = strict mode prevents it; [code] = only your own check can")  # legend
