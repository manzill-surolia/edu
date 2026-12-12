"""5C.05 · Long-Conversation Coherence, Compaction, and Session Memory

Problem: A long planning chat drifts: the goal from turn 1 (a 3-day offsite in
Lisbon for 14 people, EUR 9,000, every venue wheelchair accessible) fades behind
later details, and the history that is resent on every turn keeps growing.

Solution: The harness watches the token count after every reply. Past a threshold
it compacts: one structured call returns the hard facts (kept verbatim) and a
short summary, and the next segment starts from those alone. A session header with
the goal and the current state is then appended as a system message, so the goal
stays anchored. At the end, a check confirms the goal survived every compaction.

Flow:
  Each turn:   send the user turn -> Claude replies -> count the tokens ↺
  Over limit:  compact to facts + summary -> restart from one message -> append goal header
  Drift check: ask for the goal again -> each constraint kept or LOST

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the compaction's structured reply.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The planner's role, and the token count that triggers a compaction.
SYSTEM = "You help plan a company offsite. Keep replies under 120 words."
COMPACT_AT = 1500  # deliberately low so a short demo compacts; use your real budget

# The compaction schema: hard facts copied verbatim, the rest squeezed into a summary.
COMPACTION = {
    "type": "object",
    "properties": {  # the parts a compacted segment keeps
        "goal": {"type": "string", "description": "The user's goal, as first stated"},
        "facts": {"type": "array", "items": {"type": "string"},
                  "description": "Every number, date, name and constraint, verbatim"},
        "decided": {"type": "array", "items": {"type": "string"}},  # choices made so far
        "open": {"type": "array", "items": {"type": "string"}},  # still to settle
        "summary": {"type": "string", "description": "Under 80 words"},  # the rest
    },
    "required": ["goal", "facts", "decided", "open", "summary"],  # all five, always
    "additionalProperties": False,
}

# Ten user turns. The first states the goal; the rest pile on details.
TURNS = [
    # Turn 1: the goal, with four hard constraints that must survive every compaction.
    "Goal: plan a 3-day offsite in Lisbon for 14 people, budget EUR 9,000 total, "
    "and every venue must be wheelchair accessible. Start with the outline.",
    # Turns 2-10: details that push the goal further back in the history.
    "Which neighbourhood should we stay in?",
    "Suggest two hotels there.",
    "What about a team dinner venue for the first night?",
    "We'd like one activity on day 2. Ideas?",  # each reply adds more detail
    "Two people are vegetarian and one is coeliac. Does the dinner still work?",  # new facts
    "How do we get from the airport to the hotel as a group?",
    "Draft a day 3 schedule ending by 3 pm.",
    "Can we fit a half-day workshop room on day 2 morning?",  # turn 1 is far back now
    "Roughly how much have we committed so far?",  # needs the budget from turn 1
]


# One request with the shared settings; extra keyword arguments go to the API.
def create(messages: list, **extra):
    response = client.messages.create(model=MODEL, max_tokens=8000, system=SYSTEM,
                                      messages=messages, **extra)
    # A reply that didn't end normally is cut off: stop rather than keep a partial one.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return response


# Step 4: compacts the conversation into the schema: verbatim facts plus a summary.
def compact(messages: list) -> dict:
    """One call over the history so far, appended as a final user turn."""
    # The request to compact is added to a copy, not to the history itself.
    request = messages + [{"role": "user", "content": "Pause the planning. Compact "
                           "this conversation into the schema. Copy facts exactly."}]
    # Structured output: the reply must match COMPACTION.
    response = create(request, output_config={"effort": "low", "format": {
        "type": "json_schema", "schema": COMPACTION}})
    return json.loads("".join(b.text for b in response.content if b.type == "text"))


# Steps 5-6: builds the new, short history that replaces everything so far.
def restart(state: dict, next_turn: str) -> list:
    """SIMPLE COMPACTION: one message replaces the whole history. Keeping the last
    turns verbatim would replay thinking blocks made under the old history, which
    the preserved-thinking check rejects on newer accounts."""
    # Step 5: one user message holds the facts, the summary and the next question.
    facts = "\n".join(f"- {f}" for f in state["facts"])
    opening = (f"<facts>\n{facts}\n</facts>\n<summary>{state['summary']}</summary>\n\n"
               f"{next_turn}")
    # Step 6: a session header restates the goal and where the plan stands.
    header = (f"SESSION HEADER. Goal: {state['goal']} Decided so far: "
              f"{'; '.join(state['decided']) or 'nothing yet'}. Open: "
              f"{'; '.join(state['open']) or 'nothing'}. Every answer must serve "
              "the goal and respect every fact.")  # GOAL ANCHORING
    # The header is appended after the opening, as a system message.
    return [{"role": "user", "content": opening},
            {"role": "system", "content": header}]


# Run the ten turns, compacting whenever the last reply crossed the limit, then
# check that the goal survived.
if __name__ == "__main__":
    messages, compactions = [], 0
    for i, text in enumerate(TURNS):
        # Over the limit after the last reply: compact before this turn (steps 4-6).
        if i and used > COMPACT_AT:  # TOKEN MONITOR (from the last reply's usage)
            state = compact(messages)  # Step 4: facts + summary
            compactions += 1
            print(f"  -- compaction {compactions}: {used:,} tokens -> 1 message; "
                  f"facts kept: {len(state['facts'])}")
            messages = restart(state, text)  # the new history already holds this turn
        else:
            messages.append({"role": "user", "content": text})  # Step 1: the user turn
        # Step 2: Claude replies, and the reply joins the history.
        response = create(messages, output_config={"effort": "low"})
        messages.append({"role": "assistant", "content": response.content})
        # Step 3: count the tokens; the next request resends all of them.
        u = response.usage
        used = u.input_tokens + (u.cache_read_input_tokens or 0) + u.output_tokens
        reply = "".join(b.text for b in response.content if b.type == "text")
        print(f"turn {i + 1:>2} ({used:,} tokens): {reply[:90]!r}")  # ↺ next turn

    # Step 7 - DRIFT CHECK: do the goal's hard constraints survive the compactions?
    messages.append({"role": "user", "content": "Restate the goal in one line: city, "
                     "group size, budget and accessibility rule."})
    restated = "".join(b.text for b in create(messages).content if b.type == "text")
    # Step 8: each constraint, and the text that must appear if it was kept.
    checks = {"Lisbon": "Lisbon", "14 people": "14", "EUR 9,000": "9",
              "wheelchair": "wheelchair"}
    print(f"\nrestated goal: {restated}")
    for label, needle in checks.items():  # kept or LOST, one line per constraint
        print(f"  {'kept' if needle.lower() in restated.lower() else 'LOST'}  {label}")
