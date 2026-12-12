"""1C.02 · Subagent Design — Scope, Authority, and Isolation

Problem: A subagent that inherits every tool and the whole conversation can do
more than its job needs: a writer could look up facts of its own, a tool call
the role should never make might run, and replies come back in whatever shape
the model picks, so they can't be checked or tested.

Solution: Each subagent is a frozen spec: a role, the tools it may use, its
instructions and its output schema. Authority is enforced twice: only allowed
tools reach the API, and the loop refuses any other tool call. A subagent sees
only the context slice it is handed: the writer gets the researcher's findings,
not the notes or the researcher's transcript.

Flow:
  Set up:    frozen spec -> allowed tools only -> fresh task and context slice
  Each turn: call Claude -> tool on the allowlist? -> run it, or refuse ↺
  Finish:    no tool call -> reply matches the output schema
  Demo:      researcher finds facts -> writer gets findings only

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats context and results; dataclass freezes each spec.
import json
from dataclasses import dataclass

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model every subagent uses, and a client that reads ANTHROPIC_API_KEY.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Demo research notes. The researcher can read them; no subagent can change them.
NOTES = [
    "E-bike sales in Germany rose 9% in 2025; cargo models grew fastest.",  # demand
    "Mid-range e-bikes sell for 2,000-3,500 EUR; premium models start at 4,000 EUR.",
    "Retailers report repair waiting times of up to three weeks in spring.",  # service
]

# Every tool that exists, by name. A spec's allowlist picks from this catalogue.
TOOLS = {
    "search_notes": {  # the one tool, and it only reads
        "name": "search_notes",  # what Claude calls it
        "description": "Search the research notes for a keyword, e.g. 'price'. "
        "Returns every note that contains it. Use it before stating any fact.",
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": {  # one string: the keyword
            "type": "object",
            "properties": {"keyword": {"type": "string"}},
            "required": ["keyword"],
            "additionalProperties": False,  # nothing else
        },
    },
}


# The tool's code: a case-insensitive keyword match over the notes. It only reads.
def search_notes(keyword: str) -> str:
    hits = [note for note in NOTES if keyword.lower() in note.lower()]
    return json.dumps(hits or ["no matching notes"])  # tool results go back as text


# Tool name -> the Python function that runs it.
HANDLERS = {"search_notes": search_notes}


# A subagent's whole definition. frozen=True: nothing can widen it at runtime.
@dataclass(frozen=True)
class SubagentSpec:
    name: str  # used in logs and refusals
    role: str  # who it is, in its system prompt
    allowed_tools: tuple[str, ...]  # AUTHORITY: the least this role needs
    system_prompt: str  # precise instructions for one narrow job
    output_schema: dict  # a fixed output contract keeps results testable


# Runs one subagent: a fresh conversation, only its allowed tools, its output schema.
def run_subagent(spec: SubagentSpec, task: str, context: dict) -> dict:
    # Step 2, SCOPE: the API only ever hears about the tools on the allowlist.
    tools = [TOOLS[name] for name in spec.allowed_tools]
    params = {"tools": tools} if tools else {}  # no tools at all: leave the field out
    # Step 3, ISOLATION: a fresh conversation holding just the task and its context slice.
    messages = [{"role": "user", "content": f"Task: {task}\n"
                 f"Context: {json.dumps(context)}"}]
    for _ in range(8):  # at most 8 turns
        # Step 4: call Claude with the spec's role, instructions and output schema.
        response = client.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=f"You are the {spec.role}. {spec.system_prompt}",  # role + job
            output_config={"format": {"type": "json_schema",
                                      "schema": spec.output_schema}},  # the contract
            messages=messages,
            **params,  # tools only if the spec allows any
        )
        # A cut-off or refused turn has no usable output, so stop.
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"{spec.name} stopped early: {response.stop_reason}")
        messages.append({"role": "assistant", "content": response.content})  # keep it
        if response.stop_reason != "tool_use":
            # Steps 7-8: no tool call, so the reply already matches spec.output_schema.
            return json.loads("".join(
                b.text for b in response.content if b.type == "text"))
        results = []  # one tool_result per tool_use
        for block in response.content:
            if block.type != "tool_use":
                continue  # skip text blocks
            # Step 5: check the requested tool against the allowlist.
            if block.name in spec.allowed_tools:
                output, failed = HANDLERS[block.name](**block.input), False  # Step 6
            else:
                # Step 6, DEFENSE IN DEPTH: the API never offered this tool, but if the
                # model names it anyway, refuse it in code instead of running it.
                output, failed = f"{spec.name} may not use {block.name}", True
            print(f"  {spec.name}: {block.name}({block.input}) is_error={failed}")
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": output, "is_error": failed})  # result or refusal
        messages.append({"role": "user", "content": results})  # ↺ back to step 4
    raise RuntimeError(f"{spec.name} did not finish within 8 turns")  # turn bound hit


# Step 1: the researcher's spec: read-only, one tool, findings that cite their note.
RESEARCHER = SubagentSpec(
    name="researcher",
    role="research subagent (read-only)",
    allowed_tools=("search_notes",),  # it may read the notes, nothing more
    system_prompt="Find facts in the notes that answer the task. Report only what "
    "the notes say, and quote the note each claim came from.",
    output_schema={  # a list of claims, each with its source
        "type": "object",
        "properties": {"findings": {"type": "array", "items": {  # one finding:
            "type": "object",
            "properties": {"claim": {"type": "string"}, "source": {"type": "string"}},
            "required": ["claim", "source"],
            "additionalProperties": False,  # nothing else
        }}},
        "required": ["findings"],  # the list is always there
        "additionalProperties": False,
    },
)

# Step 1 again: the writer's spec: no tools at all, a headline and a summary out.
WRITER = SubagentSpec(
    name="writer",
    role="writing subagent",
    allowed_tools=(),  # no tools: it can only work from what it is handed
    system_prompt="Write from the findings in your context only. Add no new facts.",
    output_schema={  # a headline and a summary
        "type": "object",
        "properties": {"headline": {"type": "string"}, "summary": {"type": "string"}},
        "required": ["headline", "summary"],  # both, always
        "additionalProperties": False,
    },
)

# Steps 9-10: the researcher gathers findings, then the writer works from those alone.
if __name__ == "__main__":
    research = run_subagent(RESEARCHER, "What do e-bikes cost, and is demand growing?",
                            {"market": "Germany"})  # Step 9: a tiny context slice
    print(json.dumps(research, indent=2))
    # Step 10: the writer gets the findings only: not the notes, not the
    # researcher's transcript.
    brief = run_subagent(WRITER, "Write a two-sentence brief for a bike retailer.",
                         {"findings": research["findings"]})
    print(json.dumps(brief, indent=2))
