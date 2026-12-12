"""5A.04 · Designing a Persistent Fact Block

Problem: Over a long ordering conversation a customer gives order ids, a delivery
address, a budget and a contact preference, then corrects several of them. Left
in the chat alone, those facts get buried or contradicted: a malformed id slips
in, an old address sits next to the new one, and changing the top-level system
prompt to hold them would break the append-only history that caching and
thinking rely on.

Solution: Keep a fact block, a small, schema-checked record of what must not be
lost. Each key has a validator and a merge policy: replace-on-conflict keys keep
a superseded log, and append-only keys collect values. Soft facts age out when
no turn confirms them, and the superseded log is merged to stay small. The block
renders with a consult instruction, and each update is appended as a
mid-conversation system message while the top-level system prompt never changes,
so the history stays append-only (cache and thinking stay valid).

Flow:
  Each turn: user message -> schema check -> replace or append -> age soft facts -> append the new block ↺
  Answer:    ask the final question -> Claude consults the newest block -> print the answer

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: re validates order ids; dataclass and field define the fact block.
import re
from dataclasses import dataclass, field

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# SCHEMA: key -> (validator, merge policy, hard | soft)
SCHEMA = {
    "order_id": (lambda v: re.fullmatch(r"A-\d{4}", v), "append", "hard"),  # A-1234 only
    "delivery_address": (lambda v: len(v) > 5, "replace", "hard"),  # newest one wins
    "budget_eur": (lambda v: v.isdigit(), "replace", "hard"),
    "contact": (lambda v: v in {"email", "phone", "sms"}, "replace", "hard"),
    "mood": (lambda v: len(v) < 40, "replace", "soft"),  # soft: it can age out
}
SOFT_MAX_AGE = 4  # turns a soft fact survives without being confirmed again
MAX_HISTORY = 2  # superseded values shown; older ones merge into a count

# The consult instruction rendered above the facts: newest block wins, ask if unsure.
CONSULT = ("<facts> holds facts from this conversation, kept up to date. The newest "
           "<facts> overrides anything said earlier. Consult it before answering, "
           "and if a fact you need is missing, ask rather than guess.")


# The fact block: the current values, when each key was last confirmed, the log of
# replaced values, and a version number that goes up with every update.
@dataclass
class FactBlock:
    values: dict[str, list[str]] = field(default_factory=dict)  # key -> current value(s)
    seen: dict[str, int] = field(default_factory=dict)  # key -> last confirmed turn
    superseded: list[str] = field(default_factory=list)  # log of replaced values
    version: int = 0  # shown in the rendered block

    # Merges one turn's updates and returns the ones the schema rejected.
    def apply(self, updates: dict[str, str], turn: int) -> list[str]:
        rejected = []  # updates that failed the schema check
        for key, value in updates.items():
            # Step 2: unknown keys, and values that fail their validator, never get in.
            if key not in SCHEMA or not SCHEMA[key][0](value):  # SCHEMA CHECK
                rejected.append(f"{key}={value!r}")
                continue
            # Step 3: merge by the key's policy.
            policy, old = SCHEMA[key][1], self.values.get(key, [])
            if policy == "replace" and old and old[-1] != value:  # REPLACE-ON-CONFLICT
                # The old value goes into the superseded log, not silently away.
                self.superseded.append(f"{key}: {old[-1]!r} -> {value!r} (turn {turn})")
                self.values[key] = [value]
            elif value not in old:  # APPEND-ONLY (also a replace key's first value)
                self.values[key] = old + [value]
            self.seen[key] = turn  # confirmed this turn, so its age starts again
        self.age(turn)  # Step 4: soft facts no turn has confirmed lately lapse
        self.version += 1  # every update makes a new version
        return rejected

    # Step 4: drop soft facts that no turn has confirmed for SOFT_MAX_AGE turns.
    def age(self, turn: int) -> None:
        """AGING: soft facts lapse unless a recent turn confirmed them."""
        for key in [k for k in self.values if SCHEMA[k][2] == "soft"]:  # soft keys only
            if turn - self.seen[key] > SOFT_MAX_AGE:
                print(f"turn {turn}: soft fact {key}={self.values.pop(key)} aged out")

    # Renders the block as text: the consult instruction, then the versioned facts.
    def render(self) -> str:
        lines = [f"- {key}: {', '.join(vals)}" for key, vals in self.values.items()]
        # MERGE FOR SIZE: the newest changes in full, older ones as a count. Current
        # values are never merged away.
        lines += [f"- changed {s}" for s in self.superseded[-MAX_HISTORY:]]
        if len(self.superseded) > MAX_HISTORY:
            lines.append(f"- (+{len(self.superseded) - MAX_HISTORY} earlier changes)")
        # The consult instruction, then the facts tagged with their version.
        return f'{CONSULT}\n<facts version="{self.version}">\n' + "\n".join(lines) \
            + "\n</facts>"


# A scripted conversation. In production the updates come from an extraction call
# (see 5A.03), one per user turn.
TURNS = [
    # Turn 1: everything at once, including a soft fact (the customer's mood).
    ("Hi, I'm ordering for our team offsite. Order A-1042. Ship to 4 Elm Street, "
     "Leeds. Budget is 2400 euros, email me, not phone.",
     {"order_id": "A-1042", "delivery_address": "4 Elm Street, Leeds",
      "budget_eur": "2400", "contact": "email", "mood": "upbeat"}),  # mood is soft
    ("Add order 1077 too.", {"order_id": "1077"}),  # bad id: rejected, then fixed
    ("Sorry, that's A-1077.", {"order_id": "A-1077"}),  # append: a second order
    ("Change of plan: ship everything to 12 Mill Lane, York instead.",
     {"delivery_address": "12 Mill Lane, York"}),  # replace: Leeds is superseded
    ("Also order A-1090 and A-1093, and the budget is now 3100.",
     {"order_id": "A-1093", "budget_eur": "3100"}),  # replace: 2400 is superseded
    ("And A-1090, sorry, I missed it.", {"order_id": "A-1090"}),  # append: a fourth
    ("Actually, phone me on delivery day; email is too slow.", {"contact": "phone"}),
]

# Play the scripted turns, then ask a question that needs the latest facts.
if __name__ == "__main__":
    facts = FactBlock()
    messages = []  # the conversation history, which is only ever appended to
    for turn, (text, updates) in enumerate(TURNS, start=1):
        messages.append({"role": "user", "content": text})  # Step 1: the user's message
        rejected = facts.apply(updates, turn)  # Steps 2-4: check, merge, age
        if rejected:
            print(f"turn {turn}: rejected by the schema: {', '.join(rejected)}")
        # Step 5 (APPEND-ONLY DELIVERY): a new version follows the turn that changed it.
        messages.append({"role": "system", "content": facts.render()})
        messages.append({"role": "assistant", "content": "Noted."})
    print(facts.render())  # the final block, exactly as Claude sees it

    # Step 6: the final question needs the newest address, every order and the contact.
    messages.append({"role": "user", "content": "Where is my order going, which "
                     "orders are included, and how should you contact me?"})
    # Step 7: Claude answers from the newest block; the system prompt never changed.
    response = client.messages.create(
        model=MODEL, max_tokens=4000, output_config={"effort": "low"},
        system="You are an order assistant for a furniture shop.", messages=messages)
    if response.stop_reason != "end_turn":  # a cut-off answer isn't worth printing
        raise SystemExit(f"stopped early: {response.stop_reason}")
    # Step 8: print Claude's answer.
    print("\nClaude:", "".join(b.text for b in response.content if b.type == "text"))
