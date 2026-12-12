"""5C.03 · Why Delegate Discovery to a Subagent

Problem: Discovery means reading the wrong files before finding the right one, and
every file read stays in the context of whoever did the reading. When the main
agent explores the repository itself to find the webhook retry policy, all that
filler piles up in its own context.

Solution: Delegate discovery to a subagent with its own disposable context,
read-only tools and a short JSON return contract (an answer plus quoted evidence).
The same question is answered twice: once the main agent explores the repository
itself, once it delegates through an explore tool that runs the subagent. Compare
the main agent's context at the end of each run.

Flow:
  Alone:    main agent calls read tools -> results stay in its context ↺
  Delegate: main agent calls explore -> subagent gets a fresh context
  Subagent: calls read tools -> results stay in its own context ↺
  Return:   JSON answer + evidence -> subagent context dropped -> main agent answers -> compare sizes

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json (imported but not used in this sample).
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()


# Builds n lines of plausible but useless comments: the noise discovery has to
# read through before it finds the answer.
def filler(topic: str, n: int) -> str:
    return "\n".join(f"# {topic} helper {i}: formats, validates and logs {topic} data"
                     for i in range(n))


REPO = {  # a small in-memory repository; the answer is in two of the files
    "README.md": "Payments service. See src/ and config/.\n" + filler("docs", 30),
    # Filler files: a reader has to open or grep them to rule them out.
    "src/api/routes.py": filler("routing", 80),
    "src/api/auth.py": filler("auth", 80),
    "src/payments/charge.py": filler("charge", 90),
    # Clue 1: the webhook code loads its retry policy from a config file.
    "src/payments/webhooks.py": filler("webhook", 60) + "\nRETRY = load_policy("
                                "'config/webhooks.yaml')['retry']\n",
    "src/payments/refunds.py": filler("refund", 90),  # more filler
    "config/app.yaml": "log_level: info\n" + filler("config", 40),  # the wrong config
    # Clue 2: the config file that holds the actual retry values.
    "config/webhooks.yaml": "retry:\n  max_attempts: 6\n  backoff: exponential\n"
                            "  base_seconds: 2\n  max_seconds: 300\n",
}


# The three read-only tools are plain functions over REPO.
# list_files: every path, one per line.
def list_files() -> str:
    return "\n".join(REPO)


# read_file: one file's text, or an error message the agent can react to.
def read_file(path: str) -> str:
    return REPO.get(path, f"no such file: {path}")


# grep: matching lines as path:line: text, capped at 20 so one search can't flood
# the context.
def grep(pattern: str) -> str:
    hits = [f"{p}:{n}: {line}" for p, text in REPO.items()  # every matching line
            for n, line in enumerate(text.splitlines(), 1) if pattern in line]
    return "\n".join(hits[:20]) or "no matches"


# Builds one strict tool definition from a name, a description and its properties.
def tool(name: str, description: str, props: dict) -> dict:
    return {"name": name, "description": description, "strict": True,  # exact schema
            "input_schema": {"type": "object", "properties": props,
                             "required": list(props), "additionalProperties": False}}


# The read-only palette (used by the main agent alone, and by the subagent), and
# the code that runs each tool.
READ_TOOLS = [tool("list_files", "List every file in the repository.", {}),  # no input
              tool("read_file", "Read one file.", {"path": {"type": "string"}}),
              tool("grep", "Find lines containing a string.",
                   {"pattern": {"type": "string"}})]
HANDLERS = {"list_files": list_files, "read_file": read_file, "grep": grep}  # name -> code

RETURN_CONTRACT = {  # what comes back from the subagent, and nothing else
    "type": "object",
    "properties": {
        "answer": {"type": "string"},  # the short answer
        "evidence": {"type": "array", "items": {  # the proof, one entry per fact
            "type": "object",  # each entry: a file path and the exact line quoted
            "properties": {"path": {"type": "string"}, "quote": {"type": "string"}},
            "required": ["path", "quote"], "additionalProperties": False}},
    },
    "required": ["answer", "evidence"],  # both, every time
    "additionalProperties": False,
}


# A plain agent loop, used by both agents. Which agent it is depends only on the
# messages, tools, handlers and system prompt passed in.
def loop(messages: list, tools: list, handlers: dict, system: str,
         schema: dict | None = None) -> tuple[str, int]:
    """A plain agent loop. Returns the final text and the last request's input size."""
    # With a schema, the final answer must match it (the subagent's return contract).
    fmt = {"format": {"type": "json_schema", "schema": schema}} if schema else {}
    for _ in range(12):  # a bounded loop: at most 12 requests
        # Steps 1, 3 and 5: Claude reads the whole history and picks its tools.
        response = client.messages.create(
            model=MODEL, max_tokens=8000, system=system, tools=tools,
            output_config={"effort": "low", **fmt}, messages=messages)
        messages.append({"role": "assistant", "content": response.content})  # keep it
        # No tool asked for: this is the answer. input_tokens is this agent's context.
        if response.stop_reason != "tool_use":
            text = "".join(b.text for b in response.content if b.type == "text")
            return text, response.usage.input_tokens
        # Steps 2 and 6: run each tool; its result joins this agent's context for good.
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": b.id,
             "content": handlers[b.name](**b.input)}  # explore() runs a whole subagent
            for b in response.content if b.type == "tool_use"]})
    raise RuntimeError("no answer within 12 requests")


# The explore tool's handler: a subagent with a fresh message list, the read-only
# tools and the return contract.
def explore(question: str) -> str:
    """The subagent. Its context is created here and thrown away on return."""
    # Step 4: a fresh context holding only the question. Steps 5-6 run inside loop().
    answer, used = loop([{"role": "user", "content": question}], READ_TOOLS, HANDLERS,
                        "You explore a codebase read-only. Answer briefly and quote "
                        "the lines that prove it.", RETURN_CONTRACT)
    # Step 8: report the subagent's context size; its messages die with this call.
    print(f"    (subagent used {used:,} tokens of its own context, then discarded it)")
    return answer  # Step 7: only this compact JSON enters the main agent's context


# The question both runs answer, and the main agent's system prompt in both runs.
QUESTION = "What retry policy do payment webhooks use? Give the exact values."
MAIN_SYSTEM = "You are the lead engineer. Answer the user's question."

# Run the same question twice and compare the main agent's context at the end.
if __name__ == "__main__":
    # Steps 1-2: the main agent explores with the read tools itself.
    print("1. The main agent explores by itself")
    answer, solo = loop([{"role": "user", "content": QUESTION}], READ_TOOLS, HANDLERS,
                        MAIN_SYSTEM)  # solo: its context at the end
    print(f"  {answer[:200]}\n")

    # Step 3: this time its only tool is explore, which runs the subagent.
    print("2. The main agent delegates discovery")
    delegate = [tool("explore", "Delegate a codebase question to a read-only "  # its only tool
                     "explorer. Returns {answer, evidence}.",
                     {"question": {"type": "string"}})]
    # Step 9: the main agent answers from the subagent's compact JSON alone.
    answer, lead = loop([{"role": "user", "content": QUESTION}], delegate,
                        {"explore": explore}, MAIN_SYSTEM)
    print(f"  {answer[:200]}\n")
    # Step 10: compare the main agent's context at the end of each run.
    print(f"main agent context at the end: {solo:,} tokens alone, "
          f"{lead:,} tokens with delegation")
