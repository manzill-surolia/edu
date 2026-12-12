"""1B.06 · Handling Ambiguity and Incomplete Specifications

Problem: Requests often leave things out. "Do the competitor comparison for the
board" doesn't say whom to compare or on what, so any guess would likely waste the
work; other gaps, such as tone or format, can safely be guessed. Starting straight
away either wastes the work or hides the guesses the draft rests on.

Solution: A structured-output call lists what a request is missing, marks each gap
blocking or not and states the assumptions it would make. A blocking gap means
clarify-first: return the questions. Otherwise assume-and-proceed, then an
evaluator-optimizer loop (at most MAX_ROUNDS) improves the draft. The result
carries its assumptions so a reviewer can audit them.

Flow:
  Assess:  list the gaps -> any blocking? -> ask clarifying questions
  Proceed: record the assumptions -> generate a draft
  Refine:  evaluator judges the draft -> optimizer fixes the issues ↺
  Return:  passed or out of rounds -> draft with its assumptions

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json reads the structured assessment and verdicts.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model, its client, and the bound on the evaluator-optimizer loop.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
MAX_ROUNDS = 3  # evaluator rounds before we stop and report what is still wrong

# One gap in the request: what is missing, whether it blocks the work, and the
# question that would close it.
GAP = {
    "type": "object",
    "properties": {"item": {"type": "string"}, "blocking": {"type": "boolean"},
                   "question": {"type": "string"}},  # what to ask the requester
    "required": ["item", "blocking", "question"],
    "additionalProperties": False,
}
# The assessment: every gap, plus the assumptions Claude would make for the rest.
ASSESS_SCHEMA = {
    "type": "object",
    "properties": {"missing": {"type": "array", "items": GAP},  # every gap found
                   "assumptions": {"type": "array", "items": {"type": "string"}}},
    "required": ["missing", "assumptions"],  # both lists are always present
    "additionalProperties": False,
}
# The evaluator's verdict: pass, or fail with specific issues to fix.
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {"passed": {"type": "boolean"},  # does the draft meet the request?
                   "issues": {"type": "array", "items": {"type": "string"}}},  # to fix
    "required": ["passed", "issues"],
    "additionalProperties": False,
}


# One model call: structured output when a schema is given, plain text otherwise.
def ask(prompt: str, schema: dict | None = None) -> str:
    options = {}  # extra request parameters, empty for plain text
    # Structured output: the reply is guaranteed to parse and match the schema.
    if schema:
        options["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    response = client.messages.create(  # one call with a single user prompt
        model=MODEL, max_tokens=16000,
        messages=[{"role": "user", "content": prompt}], **options,
    )
    # A cut-off reply is neither valid JSON nor a full draft, so stop here.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return "".join(b.text for b in response.content if b.type == "text")  # text only


# Step 1: before any work, list the gaps and mark each one blocking or not.
def assess(request: str) -> dict:
    return json.loads(ask(  # the reply matches ASSESS_SCHEMA
        "Before any work starts, list what this request leaves unspecified. Mark a "
        "gap blocking only if any reasonable guess would likely waste the work, and "
        "give a question for it. For every other gap, state the assumption you "
        f"would make.\n\nRequest: {request}", ASSESS_SCHEMA))  # the request + schema


# GENERATOR: writes a draft under the stated assumptions, or revises one.
def generate(request: str, assumptions: list[str], draft: str = "",
             issues: list[str] | None = None) -> str:
    # Every draft is written under the assumptions, stated in the prompt.
    prompt = f"Request: {request}\nWork under these assumptions: {assumptions}\n"
    if draft:
        # OPTIMIZER: revise against the evaluator's issues instead of starting over.
        prompt += f"\nFix these issues: {issues}\n\nDraft:\n{draft}"
    return ask(prompt + "\n\nReturn only the deliverable.")  # plain text: the draft


# EVALUATOR: a separate call judges the draft; it does not write one.
def evaluate(request: str, assumptions: list[str], draft: str) -> dict:
    return json.loads(ask(  # the reply matches VERDICT_SCHEMA
        f"Request: {request}\nAssumptions: {assumptions}\n\nDraft:\n{draft}\n\n"
        "Does the draft fully meet the request under these assumptions? Pass it, or "
        "fail it with specific, fixable issues.", VERDICT_SCHEMA))


# The whole flow: assess, then either clarify first or assume, draft and refine.
def handle(request: str) -> dict:
    assessment = assess(request)  # Step 1: list the gaps
    blocking = [gap for gap in assessment["missing"] if gap["blocking"]]  # Step 2
    if blocking:
        # Step 3, CLARIFY-FIRST: a wrong guess here would waste all the work, so ask.
        return {"status": "needs clarification",
                "questions": [gap["question"] for gap in blocking]}

    # Step 4, ASSUME-AND-PROCEED: every assumption is written down, not left implicit.
    assumptions = assessment["assumptions"]
    draft = generate(request, assumptions)  # Step 5: the first draft
    # Steps 6-7: the evaluator-optimizer loop, bounded by MAX_ROUNDS.
    for rounds in range(1, MAX_ROUNDS + 1):
        verdict = evaluate(request, assumptions, draft)  # Step 6: judge the draft
        print(f"  round {rounds}: {'pass' if verdict['passed'] else verdict['issues']}")
        # Step 8: stop on a pass, or when the rounds run out.
        if verdict["passed"] or rounds == MAX_ROUNDS:
            break
        draft = generate(request, assumptions, draft, verdict["issues"])  # Step 7 ↺
    # Step 9: the draft, what it rests on, and anything still open.
    return {"status": "done" if verdict["passed"] else "best effort",
            "assumptions": assumptions,  # AUDITABILITY: what the draft rests on
            "open_issues": [] if verdict["passed"] else verdict["issues"],
            "draft": draft}


# Two requests: the first is too vague to start; the second's gaps can be assumed.
if __name__ == "__main__":
    for request in (
        "Do the competitor comparison for the board.",  # compare whom, on what?
        "Write a 150-word comparison of the two best-selling e-bike brands in "
        "Germany for a retail buyer.",  # gaps here can safely be assumed
    ):
        print(f"REQUEST: {request}")
        print(json.dumps(handle(request), indent=2))  # the status and what it rests on
        print()
