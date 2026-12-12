"""5C.04 · Delegation Mechanics — Prompts, Returns, and Failure Modes

Problem: A loose delegation fails in predictable ways. The subagent wanders into
files or tools it was never meant to touch, sends back a wall of text instead of
something the lead can use, or states facts the files don't support, and a lead
that trusts the result as it is passes those failures on.

Solution: A delegation is a contract. The brief gives the goal, the scope, the
constraints and the return format. A scoped tool palette and a path scope limit
what the subagent can do, and anything outside them is refused and logged as scope
creep. The return is validated: a wall of text is sent back once with a correction.
At the trust boundary the lead checks every claim (the file exists and the quoted
line is in it) before using the result.

Flow:
  Brief:    write goal, scope, constraints, format -> offer only the role's tools
  Subagent: Claude calls a tool -> check palette and path scope -> run it or refuse and log ↺
  Return:   validate the JSON -> broken? send one correction
  Trust:    check each quote in its file -> verified or REJECTED

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the subagent's return; dataclass makes the brief a
# small, immutable record.
import json
from dataclasses import dataclass

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# A tiny in-memory repository. The brief's scope covers payments and config;
# src/users/ lies outside it.
REPO = {
    # The webhook code loads its retry policy from config.
    "src/payments/webhooks.py": "from config import load\n"
                                "RETRY = load('webhooks.yaml')['retry']\n"
                                "def deliver(event):\n    ...\n",
    "src/payments/charge.py": "TIMEOUT_S = 20\ndef charge(card, amount):\n    ...\n",  # unrelated
    "src/users/profile.py": "def update_email(user, email):\n    ...\n",  # out of scope
    "config/webhooks.yaml": "retry:\n  max_attempts: 6\n  base_seconds: 2\n",  # the values
}


# Builds one strict tool definition from a name, a description and its properties.
def tool(name: str, description: str, props: dict) -> dict:
    return {"name": name, "description": description, "strict": True,  # exact schema
            "input_schema": {"type": "object", "properties": props,
                             "required": list(props), "additionalProperties": False}}


# Every tool the harness has. A role is offered only the tools in its palette.
CATALOGUE = {
    "list_files": tool("list_files", "List the files you may read.", {}),  # no input
    "read_file": tool("read_file", "Read one file.", {"path": {"type": "string"}}),
    "write_file": tool("write_file", "Overwrite a file.",  # never offered to the explorer
                       {"path": {"type": "string"}, "text": {"type": "string"}}),
}
PALETTES = {"explorer": ("list_files", "read_file"),  # SCOPED TOOL PALETTES
            "fixer": ("list_files", "read_file", "write_file")}

# The return format: a short answer plus one claim (path + exact quote) per fact.
RETURN_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"},  # short; its length is checked in code
                   "claims": {"type": "array", "items": {  # one claim per fact
                       "type": "object",
                       "properties": {"path": {"type": "string"},  # the file
                                      "quote": {"type": "string"}},  # its exact line
                       "required": ["path", "quote"], "additionalProperties": False}}},
    "required": ["answer", "claims"],  # both, every time
    "additionalProperties": False,
}
MAX_ANSWER_CHARS = 400  # a longer answer is a wall of text: it gets sent back


# The delegation prompt as data. frozen=True: a brief can't change once it is sent.
@dataclass(frozen=True)
class Brief:  # THE DELEGATION PROMPT, as data
    goal: str  # what to find out
    scope: tuple[str, ...]  # path prefixes the subagent may touch
    constraints: tuple[str, ...]  # rules such as read-only or a tool-call budget
    role: str = "explorer"  # picks the tool palette

    # The brief as text: goal, scope, constraints, then the return format.
    def prompt(self) -> str:
        return (f"Goal: {self.goal}\nScope: only files under {', '.join(self.scope)}\n"
                f"Constraints: {'; '.join(self.constraints)}\n"  # one line per part
                f"Return: JSON with a short answer (under {MAX_ANSWER_CHARS} "
                "characters) and one claim per fact, each quoting the exact line.")


# Runs one tool call inside the brief's limits. Anything outside them is refused,
# logged as scope creep and returned as an error the subagent can read.
def run_tool(name: str, args: dict, brief: Brief, creep: list[str]) -> tuple[str, bool]:
    # Step 4: check the palette. The API never offered other tools; refuse anyway.
    if name not in PALETTES[brief.role]:
        creep.append(f"tool {name}")  # Step 5: refuse and log the scope creep
        return f"{name} is not available to the {brief.role}", True
    # list_files shows only the paths inside the scope.
    if name == "list_files":
        return "\n".join(p for p in REPO if p.startswith(brief.scope)), False
    if not args["path"].startswith(brief.scope):  # PATH SCOPE (step 4)
        creep.append(f"read outside scope: {args['path']}")
        return f"{args['path']} is outside your scope {brief.scope}", True
    # Step 5: in scope, so run it: the file's text, or an error if it doesn't exist.
    return REPO.get(args["path"], f"no such file: {args['path']}"), False


# Checks the subagent's return. On failure, the message it returns becomes the
# one correction sent back.
def validate(raw: str) -> tuple[dict | None, str | None]:
    """RETURN CONTRACT: it parses, it's short, and every fact has a claim."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:  # not JSON at all
        return None, "Return JSON only, matching the schema."
    # A wall of text: too long to use as it is.
    if len(data["answer"]) > MAX_ANSWER_CHARS:
        return None, (f"Your answer is {len(data['answer'])} characters. Cut it to "
                      f"under {MAX_ANSWER_CHARS} and move details into claims.")
    if not data["claims"]:  # facts with nothing to back them
        return None, "Add at least one claim that quotes the line it rests on."
    return data, None


# Runs one delegation: the subagent loop with the role's palette, the return
# contract enforced, and one correction allowed.
def delegate(brief: Brief) -> tuple[dict, list[str]]:
    tools = [CATALOGUE[name] for name in PALETTES[brief.role]]  # Step 2: the role's tools
    # The conversation starts with the brief; creep collects every refused action.
    messages, creep, retried = [{"role": "user", "content": brief.prompt()}], [], False
    for _ in range(10):  # a bounded loop: at most 10 requests
        # Step 3: Claude works from the brief and may call a tool.
        response = client.messages.create(
            model=MODEL, max_tokens=8000, tools=tools, messages=messages,
            system=f"You are a read-only {brief.role} subagent.",
            output_config={"effort": "low", "format": {  # the return format, as a schema
                "type": "json_schema", "schema": RETURN_SCHEMA}})
        messages.append({"role": "assistant", "content": response.content})  # keep it
        # Tool calls: run each one through the scope checks (steps 4-5), then loop.
        if response.stop_reason == "tool_use":
            results = []
            for b in response.content:
                if b.type == "tool_use":  # one result per tool call
                    out, err = run_tool(b.name, b.input, brief, creep)
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": out, "is_error": err})  # refusals are errors
            messages.append({"role": "user", "content": results})
            continue
        # Step 6: no tool call, so this is the return; validate it.
        data, problem = validate("".join(b.text for b in response.content
                                         if b.type == "text"))
        if data:  # the contract holds: hand the result to the lead
            return data, creep
        # Step 7: one correction. A second broken return ends the delegation.
        if retried:
            raise RuntimeError(f"return contract still broken: {problem}")
        retried = True  # ONE CORRECTION, appended, then give up
        messages.append({"role": "user", "content": problem})
    raise RuntimeError("the subagent did not finish")


# The lead's check at the TRUST BOUNDARY: each claim is tested against the files.
def verify(data: dict) -> list[str]:
    """TRUST BOUNDARY: the lead checks claims instead of trusting them."""
    report = []
    for c in data["claims"]:
        # Step 8: the file must exist and contain the quoted line.
        ok = c["path"] in REPO and c["quote"].strip() in REPO[c["path"]]
        # Step 9: a claim that fails the check is REJECTED, not used.
        report.append(f"{'verified' if ok else 'REJECTED'}  {c['path']}: {c['quote']}")
    return report


# Delegate one question with a tight brief, then verify what comes back.
if __name__ == "__main__":
    # Step 1: the brief. The scope leaves out src/users/; the constraints set the rules.
    brief = Brief(goal="Find the retry policy for payment webhooks, with values.",
                  scope=("src/payments/", "config/"),
                  constraints=("read-only", "at most 6 tool calls", "no guessing"))
    print(brief.prompt(), "\n")  # the delegation prompt, as the subagent sees it
    data, creep = delegate(brief)
    print(f"answer: {data['answer']}")
    # Steps 8-9: check every claim before trusting the answer.
    for line in verify(data):
        print(f"  {line}")
    print(f"scope creep: {creep or 'none'}")  # every refused tool or path
