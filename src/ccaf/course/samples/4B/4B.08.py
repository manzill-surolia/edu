"""4B.08 · Conversation State, Context Accumulation, Turn Management

Problem: The API is stateless, so a chat is whatever the app sends on each request,
and it grows with every turn; one pasted order history can use more budget than many
turns. Editing the system prompt or earlier messages mid-session breaks the prompt
cache and the thinking signatures, and a history that only grows eventually no longer
fits the budget.

Solution: A Conversation class holds what a chat carries: a frozen system prompt and
an append-only history with every assistant turn kept as returned. Each turn is
cached, counted against a token budget before it is sent, and logged with its usage.
Over budget, one call summarizes the whole history and the chat restarts from the
summary, with any mid-session instructions sent again as a system message.

Flow:
  Send:    user turn -> count tokens -> compact if over -> cached call -> keep reply -> log usage ↺
  Compact: summarize history -> clear messages -> summary + new turn -> re-add instructions

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json prints the roles left in the history at the end.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, a client that reads ANTHROPIC_API_KEY, and the token budget.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()
BUDGET = 1500  # input tokens per request; deliberately small so the demo compacts

# The frozen system prompt: the assistant's job, plus one order and the stock in tags.
SYSTEM = """You are the support assistant of a small online shop. Answer questions
about orders, stock and returns in two or three sentences.
<order id="A-1001">2 x SKU-7 in grey, backordered, restock 2026-10-14</order>
<stock>SKU-7 blue: 12 on hand. SKU-7 grey: 0 on hand.</stock>"""

# The summary's shape: facts, decisions and open items, so nothing important is lost.
SUMMARY = {
    "type": "object",
    "properties": {
        "facts": {"type": "array", "items": {"type": "string"}},  # ids, dates, amounts
        "decisions": {"type": "array", "items": {"type": "string"}},  # what was agreed
        "open_items": {"type": "array", "items": {"type": "string"}},  # still to do
    },
    "required": ["facts", "decisions", "open_items"],  # all three, even if empty
    "additionalProperties": False,
}

# SERVER-SIDE COMPACTION (beta), as an alternative to compact() below: send
# betas=["compact-2026-01-12"] and context_management={"edits": [{"type":
# "compact_20260112"}]} to client.beta.messages.create(). The API summarizes earlier
# context when it grows large and returns a compaction block; append response.content
# so that block goes back on every later request.


# Everything one chat carries between requests, and the rules for changing it.
class Conversation:
    """STATE: the API is stateless, so the conversation is whatever you send: the
    system prompt, the messages (user turns, assistant turns with their thinking
    blocks, mid-session system messages) and the instructions still in force."""

    # A new chat: the frozen system prompt, the budget, and empty history and logs.
    def __init__(self, system: str, budget: int) -> None:
        # Never edit system, tools or earlier messages mid-session: that breaks the
        # prompt cache and the thinking signatures (a replayed block can be a 400).
        self.system = system
        self.budget = budget
        self.messages: list[dict] = []  # append-only history
        self.instructions: list[str] = []  # mid-session instructions still in force
        self.log: list[dict] = []  # one usage row per turn

    # The input tokens a request would use, counted before it is sent.
    def count(self, messages: list[dict]) -> int:
        return client.messages.count_tokens(
            model=MODEL, system=self.system, messages=messages).input_tokens

    # One request with the frozen system prompt; stops on a refusal or cut-off.
    def call(self, messages: list[dict], **options) -> anthropic.types.Message:
        response = client.messages.create(
            model=MODEL, max_tokens=16000, system=self.system, messages=messages,
            cache_control={"type": "ephemeral"},  # AUTOMATIC CACHING of the prefix
            **options)
        if response.stop_reason != "end_turn":  # don't keep a broken turn
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        return response

    # One turn of the chat: check the budget, compact if needed, call, store, log.
    def send(self, text: str, instruction: str | None = None) -> str:
        turn = [{"role": "user", "content": text}]  # Step 1: the user turn
        if instruction:
            # MID-SESSION INSTRUCTION: a system message after the user turn. The
            # top-level system prompt stays byte-identical.
            self.instructions.append(instruction)  # remembered for compaction
            turn.append({"role": "system", "content": instruction})
        tokens = self.count(self.messages + turn)  # Step 2: TURN MANAGEMENT: check first
        compacted = tokens > self.budget and bool(self.messages)  # an empty history can't shrink
        if compacted:  # Step 3: over budget, so compact before sending
            turn = self.compact(text)
        self.messages += turn
        response = self.call(self.messages)  # Step 4: the cached call
        # Step 5: ACCUMULATION: the full content goes in, thinking blocks included,
        # unmodified.
        self.messages.append({"role": "assistant", "content": response.content})
        # Step 6: log what was counted, what was billed and what came from the cache.
        usage = response.usage
        self.log.append({"counted": tokens, "input": usage.input_tokens,
                         "output": usage.output_tokens,
                         "cache_read": usage.cache_read_input_tokens or 0,  # reused
                         "cache_write": usage.cache_creation_input_tokens or 0,  # new
                         "compacted": compacted})
        return "".join(b.text for b in response.content if b.type == "text")

    # Replaces the whole history with a summary, then starts again from it.
    def compact(self, text: str) -> list[dict]:
        """SIMPLE COMPACTION: one call summarizes the WHOLE history, then the history
        restarts as a single user message holding that summary and the new turn."""
        # Step 7: summarize the whole history into the SUMMARY shape.
        ask = {"role": "user", "content": "Summarize this conversation for the "
               "assistant who will continue it: the facts established, the decisions "
               "made and the open items. Keep order ids, dates and amounts exact."}
        response = self.call(self.messages + [ask], output_config={  # history + ask
            "format": {"type": "json_schema", "schema": SUMMARY}})
        summary = "".join(b.text for b in response.content if b.type == "text")  # JSON
        # Step 8: replay nothing from before the summary. Keeping the latest turns
        # verbatim after it breaks preserved thinking on Opus 5.5: their thinking blocks
        # were made with the full history present, and replaying them without it is a
        # 400. Any compaction also starts a new prompt cache.
        self.messages = []
        # Step 9: one user message: the summary, then the new turn's text.
        turn = [{"role": "user", "content": f"<summary>{summary}</summary>\n\n{text}"}]
        if self.instructions:  # Step 10: instructions keep their system authority
            turn.append({"role": "system", "content": "\n".join(self.instructions)})
        return turn


# A scripted chat whose third turn pastes a long order history, forcing compaction.
if __name__ == "__main__":
    chat = Conversation(SYSTEM, BUDGET)
    # CONTEXT ACCUMULATION: one pasted document can use more budget than many turns.
    # Turn 3 compacts the chat before it; the paste rides along verbatim in the
    # restarted history, so turn 4 compacts again and folds the paste into the summary.
    # The paste: 100 made-up order lines, every 25th still in transit.
    orders = "\n".join(f"A-{1100 + n}: {n % 4 + 1} x SKU-{n % 9 + 1}, ordered 2026-0"
                       f"{n % 9 + 1}-{n % 27 + 1:02d}, "  # a varied order date
                       f"{'in transit' if n % 25 == 0 else 'delivered'}"
                       for n in range(100))
    # Five turns: (message, optional mid-session instruction).
    script = [
        ("Hi, I ordered two SKU-7 on A-1001. When will they ship?", None),
        ("Could you switch them to blue so they ship sooner?", None),  # a decision
        ("We are a cafe and order a lot. Here is our order history. Does anything "
         f"look late?\n{orders}", None),  # the big paste
        ("Can I pay for the blue ones by invoice?",
         "The customer switched the shop to German. Reply in German from now on."),
        ("What did we agree about the colour?", None),  # must survive compaction
    ]
    for text, instruction in script:
        print(f"> {text.splitlines()[0]}")  # first line only, not the whole paste
        print(f"  {chat.send(text, instruction)}")
    # The log: per turn, tokens counted, billed, read from and written to the cache.
    print(f"\n{'turn':>4}{'counted':>9}{'input':>7}{'output':>8}{'cache read':>12}"
          f"{'cache write':>13}  compacted")
    for n, row in enumerate(chat.log, 1):  # one row per turn
        print(f"{n:>4}{row['counted']:>9}{row['input']:>7}{row['output']:>8}"
              f"{row['cache_read']:>12}{row['cache_write']:>13}  {row['compacted']}")
    # What survived: the roles of the messages left after the last compaction.
    print("\nHistory now holds", len(chat.messages), "messages:",
          json.dumps([m["role"] for m in chat.messages]))
