"""4B.07 · Designing Effective Multi-Turn Interactions

Problem: A product listing for SKU-7 depends on facts the request doesn't give
(price, size, material, warranty). Done in one turn, the model either guesses them,
and a guessed fact on a product page is a promise the shop has to keep, or writes a
full draft before anyone has approved the outline. A back-and-forth with no limit
may also never end.

Solution: Write the listing over several turns. Each turn Claude returns a structured
decision: ask when facts are missing, propose an outline for a person to approve, or
answer with the listing, which is then refined from targeted feedback. Scripted
replies stand in for the shop owner, and a turn limit keeps the run bounded.

Flow:
  Each turn: ask, propose or answer -> keep the full reply -> owner replies -> append it ↺
  Owner:     facts on ask -> approve the outline -> one targeted change -> accept the listing

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses Claude's structured turn decision.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, a client that reads ANTHROPIC_API_KEY, and the turn limit.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
MAX_TURNS = 6  # BOUNDED: stop even if the listing is never accepted

# The system prompt defines the three actions and when to use each: ask for all the
# missing facts at once, propose an outline first, and revise only what the feedback
# names.
SYSTEM = """You write product listings for a small online shop, working with the shop
owner over several turns. Each turn, choose one action:
- ask: a fact the listing depends on is missing (price, size, material, warranty). A
  guessed fact on a product page is a promise the shop has to keep, so ask for all the
  missing facts in one message instead of guessing.
- propose: a short outline of the listing, so the owner can redirect it before you
  write the whole thing.
- answer: the full listing, or a revision after feedback. When revising, change only
  what the feedback asks for and keep the rest word for word."""

# A STRUCTURED TURN DECISION: the code reads the action instead of guessing it.
TURN = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["ask", "propose", "answer"]},  # one of 3
        "message": {"type": "string"},  # the question, the outline or the listing
        "missing_facts": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["action", "message", "missing_facts"],  # all three, every turn
    "additionalProperties": False,
}

# The facts the owner gives when asked: price, material, size, light, warranty, colours.
FACTS = ("Price 49 EUR. Arc desk lamp, aluminium, 45 cm arm, warm-white LED that "
         "dims in five steps. Two-year warranty. Colours: black and white.")


# Step 6: the outline review. Approves an outline that already shows the price.
def reviewer(outline: str) -> str:
    # HUMAN REVIEW: a real UI pauses here until a person approves or edits the
    # outline. The scripted reviewer approves an outline that mentions the price.
    if "price" in outline.lower() or "EUR" in outline:
        return "Approved. Go ahead and write it."
    return "Put the price near the top, then go ahead and write it."  # approve + one fix


# The shop owner's side of the conversation, scripted, with a little state.
class Owner:
    """Scripted replies from the shop owner, so the run needs nobody at the keyboard."""

    # What has happened so far: facts given, outline approved, drafts received.
    def __init__(self) -> None:
        self.facts_given = self.approved = False
        self.drafts = 0

    # Picks the owner's reply to Claude's action; None means the listing is accepted.
    def reply(self, action: str, message: str) -> str | None:
        if action == "ask":  # CLARIFICATION TURN
            # Step 5: the facts on the first ask; a second ask gets "that's all".
            if self.facts_given:  # asked before: there are no more facts
                return "That's all I know. Mark anything you had to assume."
            self.facts_given = True
            return FACTS
        if action == "propose":  # Step 6: the outline goes to the reviewer
            self.approved = True
            return reviewer(message)
        if not self.approved:  # TURN SEQUENCE: outline and approval before a draft
            return "Please send me a short outline first."
        self.drafts += 1  # a draft arrived
        if self.drafts == 1:  # Step 7: ITERATIVE REFINEMENT: one targeted change
            return "Good. Change only the first sentence: lead with the dimmable light."
        return None  # Step 8: accepted


# The multi-turn loop: Claude decides, the owner replies, until accepted or out of turns.
def run(request: str) -> str | None:
    messages = [{"role": "user", "content": request}]
    owner, listing = Owner(), None  # the latest listing, kept in case the run stops
    for turn in range(1, MAX_TURNS + 1):  # ↺ steps 1-4, at most MAX_TURNS times
        # Step 1: Claude picks one action (ask, propose or answer) as structured output.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, system=SYSTEM, messages=messages,  # all turns
            output_config={"format": {"type": "json_schema", "schema": TURN}},
        )
        # A refusal or cut-off ends the run with whatever listing exists so far.
        if response.stop_reason != "end_turn":
            print(f"  turn {turn}: stopped early ({response.stop_reason})")
            return listing
        # Step 2: append the full content (thinking blocks included), unmodified.
        messages.append({"role": "assistant", "content": response.content})
        decision = json.loads("".join(b.text for b in response.content
                                      if b.type == "text"))  # the JSON decision
        action = decision["action"].lower()  # enum casing is not guaranteed
        print(f"  turn {turn}  claude: {action:8}{decision['message'][:58]!r}")
        if action == "answer":  # remember the newest draft
            listing = decision["message"]
        answer = owner.reply(action, decision["message"])  # Step 3: the owner replies
        if answer is None:  # accepted: the run is done
            return listing
        print(f"          owner:  {answer[:66]!r}")
        messages.append({"role": "user", "content": answer})  # Step 4: append the reply
    # The turn limit stops the loop even if the listing was never accepted.
    print(f"  turn limit reached ({MAX_TURNS})")
    return listing


# One request, several turns, then the final listing.
if __name__ == "__main__":
    listing = run("Write the product listing for SKU-7 for our shop page.")
    print("\nFinal listing:\n" + (listing or "(none: the run ended before a draft)"))
