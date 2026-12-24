"""
Keeps a multi-turn conversation going and shows how its context grows.

  - The API is stateless: the whole history is sent every turn.
  - Assistant content goes back exactly as it was returned.
  - Old turns are trimmed; the user's facts stay pinned in the system.

Run:
  python 08_multi_turn.py --offline   scripted turns, shows token growth
                                      and trimming
  python 08_multi_turn.py
"""
import os
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
SYSTEM = "You are a travel-planning assistant. Keep answers under 80 words."


class Conversation:
    """
    A minimal conversation manager.

    - history:   the full message list resent every turn (the API is stateless)
    - pinned:    durable facts restated in every request, so they survive
                 trimming and do not depend on the model finding turn 2
    - max_turns: a simple sliding window. Real systems summarise or use
                 server-side compaction instead of dropping.
    """

    def __init__(self, client=None, max_turns: int = 6):
        self.client = client
        self.history: list[dict] = []
        self.pinned: dict[str, str] = {}
        self.max_turns = max_turns

    def remember(self, key: str, value: str) -> None:
        self.pinned[key] = value

    def _system(self) -> list[dict]:
        # -------------------------------------------------------------------
        # Stable instructions first (cacheable), then the pinned facts. The
        # pinned block changes rarely, so most turns still hit the cache.
        # -------------------------------------------------------------------
        facts = "\n".join(f"- {k}: {v}" for k, v in sorted(self.pinned.items()))
        return [
            {"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": f"<known_facts>\n{facts or '- none yet'}\n</known_facts>"},
        ]

    def _window(self) -> list[dict]:
        # Keep the last N exchanges. The window must start on a user message.
        window = self.history[-2 * self.max_turns:]
        while window and window[0]["role"] != "user":
            window = window[1:]
        return window

    def send(self, text: str, scripted_reply: str | None = None) -> str:
        self.history.append({"role": "user", "content": text})
        if self.client is None:
            reply_blocks = [{"type": "text", "text": scripted_reply or "(scripted)"}]
            reply_text = reply_blocks[0]["text"]
        else:
            # ---------------------------------------------------------------
            # Top-level cache_control caches the last cacheable block, i.e.
            # the whole history so far. Next turn, that prefix is a cache read.
            # ---------------------------------------------------------------
            resp = self.client.messages.create(
                model=MODEL, max_tokens=1024, system=self._system(),
                messages=self._window(), cache_control={"type": "ephemeral"},
            )
            reply_blocks = resp.content  # full blocks, not just text
            reply_text = "".join(b.text for b in resp.content if b.type == "text")
            print(f"   [input {resp.usage.input_tokens}, cache read {resp.usage.cache_read_input_tokens}]")
        self.history.append({"role": "assistant", "content": reply_blocks})
        return reply_text


def approx_tokens(messages: list[dict]) -> int:
    # Rough offline estimate (~4 chars per token). Use client.messages.count_tokens for real numbers.
    return sum(len(str(m["content"])) for m in messages) // 4


def main() -> None:
    offline = "--offline" in sys.argv or not os.environ.get("ANTHROPIC_API_KEY")
    client = None
    if not offline:
        import anthropic

        client = anthropic.Anthropic()
    convo = Conversation(client, max_turns=3)
    convo.remember("traveller", "Priya, vegetarian, travelling with a toddler")

    turns = [
        ("I'm planning 4 days in Lisbon in April.", "Great choice; April is mild."),
        ("Which neighbourhood should we stay in?", "Try Principe Real: quieter, close to parks."),
        ("Any day trips?", "Sintra by train, about 40 minutes."),
        ("What about food?", "Plenty of vegetarian tascas in the centre."),
        ("Remind me what you know about us?", "You are Priya, vegetarian, with a toddler."),
    ]
    for user, scripted in turns:
        reply = convo.send(user, scripted)
        print(f"user: {user}\nassistant: {reply}")
        print(f"   history {len(convo.history)} msgs, ~{approx_tokens(convo.history)} tokens; "
              f"sent window {len(convo._window())} msgs\n")
    # The last answer still knows the traveller details because they are pinned,
    # even though turn 1 has slid out of the window.


if __name__ == "__main__":
    main()
