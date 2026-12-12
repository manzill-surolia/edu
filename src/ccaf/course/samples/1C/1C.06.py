"""1C.06 · In-Context State vs. External Memory

Problem: An assistant that keeps everything in the messages list forgets it all
when the process ends, so the next session can't say who the client is, what the
budget cap is or when the brief is due; and keeping every turn in context forever
makes the context grow without limit.

Solution: A hybrid of two kinds of state. Hot state is the last few turns in the
messages list: fast, but gone when the process ends. Cold storage is a sqlite3
file of facts: durable and queryable. In this hybrid, Claude gets remember and
recall tools and decides what to persist and what to fetch. Recall here ranks
facts by keyword overlap; production systems rank by vector similarity.

Flow:
  Hot state: add the user turn -> keep the last 3 turns
  Tool loop: call Claude -> remember or recall -> run it on the sqlite file ↺
  Session 1: user states lasting facts -> Claude saves them to cold storage
  Session 2: empty hot context -> Claude recalls the facts -> answer from memory

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library tools for the two kinds of memory.
import json  # tool results go back to Claude as JSON text
import os  # file paths, and deleting the old database
import re  # splits text into keywords for recall
import sqlite3  # COLD STORAGE: a durable, queryable file
import tempfile  # a temp folder for the database file
from contextlib import closing  # always closes the database connection

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model, its client, where cold storage lives and how much hot state to keep.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
DB_PATH = os.path.join(tempfile.gettempdir(), "ccaf_1c06_memory.db")  # outlives the run
HOT_TURNS = 3  # HOT STATE: how many recent user turns stay in context

# The system prompt says what is worth saving and when to look things up.
SYSTEM = (  # remember lasting facts, recall before answering
    "You are a research assistant with long-term memory. When the user states a "
    "lasting fact (client, budget, deadline, preference), save it with remember, one "
    "fact per call. Before answering about earlier work, use recall. Say which facts "
    "came from memory."  # so the user can tell memory from new input
)
# The two memory tools. Claude decides when to call each; code runs them on sqlite.
TOOLS = [
    {
        "name": "remember",  # writes to cold storage
        "description": "Save one durable fact to long-term memory so later sessions "
        "can use it. Use it for facts worth keeping, not for small talk.",
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": {  # one string: the fact
            "type": "object",
            "properties": {"fact": {"type": "string"}},
            "required": ["fact"],
            "additionalProperties": False,  # nothing else
        },
    },
    {
        "name": "recall",  # reads from cold storage
        "description": "Search long-term memory with a few keywords, e.g. 'client "
        "budget'. Returns the best-matching saved facts. Use it before answering "
        "questions about earlier sessions.",
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": {  # one string: the keywords
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,  # nothing else
        },
    },
]


# Every read and write to cold storage goes through this one helper.
def db(sql: str, params: tuple = ()) -> list[tuple]:
    """COLD STORAGE: every call opens the file, so nothing lives in process memory."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS facts (fact TEXT NOT NULL)")  # first use
        rows = conn.execute(sql, params).fetchall()
        conn.commit()  # make writes durable before the connection closes
        return rows


# The lowercase keywords of a text, for the ranking in recall().
def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


# Fetches the k saved facts that share the most keywords with the query.
def recall(query: str, k: int = 3) -> list[str]:
    # Keyword overlap keeps the sample dependency-free. Production systems embed facts
    # and queries and rank by vector similarity (semantic retrieval), so a query for
    # "cost" also finds a fact about "price".
    facts = [fact for (fact,) in db("SELECT fact FROM facts")]  # every saved fact
    scored = sorted(((len(words(query) & words(f)), f) for f in facts), reverse=True)
    return [fact for score, fact in scored if score > 0][:k]  # best first, no misses


# Runs the memory tool Claude picked, on the sqlite file.
def run_tool(name: str, args: dict) -> str:
    if name == "remember":
        db("INSERT INTO facts (fact) VALUES (?)", (args["fact"],))  # persist one fact
        print(f"    -> cold storage  remember: {args['fact']}")
        return "saved"
    hits = recall(args["query"])  # the only other tool is recall
    print(f"    <- cold storage  recall({args['query']!r}): {hits}")
    return json.dumps(hits)


# HOT STATE: drops older turns so the context stays small.
def trim(messages: list[dict]) -> list[dict]:
    """Keep the last HOT_TURNS user turns whole, so tool_use/tool_result pairs stay."""
    starts = [i for i, m in enumerate(messages)
              if m["role"] == "user" and isinstance(m["content"], str)]  # not tool results
    return messages[starts[-HOT_TURNS]:] if len(starts) > HOT_TURNS else messages


# One session: a fresh, empty context, with only the sqlite file carried over.
def session(name: str, turns: list[str]) -> None:
    messages: list[dict] = []  # HOT STATE: every session starts with an empty context
    stored = len(db("SELECT fact FROM facts"))  # what cold storage already holds
    print(f"\n{name}: hot context holds 0 messages, cold storage holds {stored} facts")
    for text in turns:
        print(f"  user: {text}")
        # Steps 1-2: add the user turn, then keep only the last HOT_TURNS turns.
        messages = trim(messages + [{"role": "user", "content": text}])
        # Steps 3-5, the tool loop: Claude may call remember or recall before it answers.
        while True:
            # Step 3: call Claude with the system prompt, both tools and the hot context.
            response = client.messages.create(model=MODEL, max_tokens=16000,
                                              system=SYSTEM, tools=TOOLS,
                                              messages=messages)
            # A cut-off or refused turn can't be continued.
            if response.stop_reason in ("max_tokens", "refusal"):
                raise RuntimeError(f"stopped early: {response.stop_reason}")
            messages.append({"role": "assistant", "content": response.content})  # keep it
            # No tool call means Claude has answered: leave the tool loop.
            if response.stop_reason != "tool_use":
                break
            # Step 4: Claude chose remember or recall. Step 5: run it on the sqlite file.
            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue  # skip text blocks
                # A database error goes back to Claude as an error result, not a crash.
                try:
                    output, failed = run_tool(block.name, block.input), False  # Step 5
                except sqlite3.Error as e:
                    output, failed = f"memory error: {e}", True
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output, "is_error": failed})  # one per call
            messages.append({"role": "user", "content": results})  # ↺ back to step 3
        answer = "".join(b.text for b in response.content if b.type == "text")  # reply
        print(f"  claude (hot context: {len(messages)} messages): {answer}")


# Two sessions over the same sqlite file, as if the program ran twice.
if __name__ == "__main__":
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)  # start the demo from an empty memory
    # Steps 6-7: session 1 states lasting facts, which Claude should save with remember.
    session("Session 1", [
        "I'm starting a market brief on e-bikes for Velo GmbH. The budget cap is "
        "2,500 EUR per bike and the target market is Germany.",
        "One more thing: the brief is due on 14 October.",  # a second fact, a turn later
    ])
    # The process could end here. Only the sqlite file carries over to session 2.
    # Steps 8-10: an empty hot context, so the answer has to come from recall.
    session("Session 2", ["Remind me: who is the client, what is the budget cap, "
                          "and when is the brief due?"])
