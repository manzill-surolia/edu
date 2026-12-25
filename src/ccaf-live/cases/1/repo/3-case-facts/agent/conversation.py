"""
A support conversation whose case facts a condensed history can't lose.

Old messages become a recap; exact values travel beside it.
  - The run sends the same three messages twice:
    first with no case facts, then with them.
  - The last reply is checked against the facts before it goes out.

Run:
  python -m agent.conversation          scripted replies, no key
  python -m agent.conversation --live   real Claude (key in .env)
"""

from __future__ import annotations

import re

from agent.history import as_text, condense
from agent.prompts import FACTS_RULE, SYSTEM
from claude_env import MODEL
from facts.case_facts import CaseFacts, quiet
from facts.closing import closing_reply, missing
from mcp_server.tools import TOOLS, call_tool

MAX_ROUNDS = 12  # safety net only


def text_block(text: str) -> dict:
    return {"type": "text", "text": text}


class Conversation:
    """One customer's case over any number of messages. send_facts=False is the agent before the fix: it collects the
    same facts, so a run can show what was missing, but it doesn't send them."""

    def __init__(self, client, *, send_facts: bool = True, log=quiet):
        self.client, self.send_facts, self.log = client, send_facts, log
        self.system = f"{SYSTEM}\n\n{FACTS_RULE}" if send_facts else SYSTEM
        self.facts = CaseFacts(log if send_facts else quiet)
        self.messages: list[dict] = []
        self.sent_block = ""  # the newest facts block in self.messages
        self.last_request = ""  # everything the newest request held, as text

    # new_facts(): the facts block for the next request, or nothing when it hasn't changed.
    #   def new_facts(...)  makes a function with this name; send() calls it
    #                       for each new message and after each tool round
    #   self                the Conversation it works on
    #   -> list[dict]       returns one text block, {"type": "text", "text":
    #                       "<case_facts>..."}, in a list; or [] if not new
    def new_facts(self) -> list[dict]:
        # We get the current facts as text from self.facts.block(); it is '' while there are none.
        block = self.facts.block()

        # When the facts are not sent (send_facts=False, the agent before the fix) or this same block was sent last, we return an empty list.
        #   not self.send_facts       True for the agent before the fix
        #   block == self.sent_block  True when this block was sent last
        #   or                        either one is enough
        if not self.send_facts or block == self.sent_block:
            return []

        #   Good practice: Send a facts block written by code with every request, in the newest user turn, outside any recapped history, so the model always sees the exact values.

        #   Bad practice: Leaving the facts in old messages or trusting the recap to carry them: once the history is condensed, the values are gone from what the model reads.

        # Step 3:

        # We remember this block in self.sent_block, so the same block is not sent again while nothing changes.
        self.sent_block = block

        # We cut the block into its lines with splitlines(): "<case_facts>", one line per fact, "</case_facts>".
        block_lines = block.splitlines()

        # The fact lines are all the lines but the two <case_facts> tag lines, so we take 2 from the count (len()).
        fact_lines = len(block_lines) - 2

        # We log how many fact lines go with the request and the block's length in characters: "[3] ... 7 line(s), 401 characters".
        #   f"..."        a text with a value in each { }
        #   {fact_lines}  the number of fact lines: 7
        #   {len(block)}  the block's length in characters: 401
        self.log(f"[3] facts sent with the request: {fact_lines} line(s), {len(block)} characters")

        # We return the block as one text content block, made by text_block(), for the newest user turn.
        return [text_block(block)]

    def send(self, message: str) -> str:
        """One message of the customer. Returns the agent's reply."""
        message = re.sub("case_facts", "case facts", message, flags=re.IGNORECASE)  # only our code writes a facts block
        recap = condense(self.client, self.messages, self.log)
        if recap:  # the old messages are gone, and the facts block with them: it is sent again
            self.messages, self.sent_block, message = [], "", f"<recap>\n{recap}\n</recap>\n\n{message}"
        self.messages.append({"role": "user", "content": [*self.new_facts(), text_block(message)]})

        for _ in range(MAX_ROUNDS):
            self.last_request = f"{self.system}\n{as_text(self.messages)}"
            response = self.client.messages.create(model=MODEL, max_tokens=16000, system=self.system, tools=TOOLS,
                                                   messages=list(self.messages))
            if response.stop_reason not in ("tool_use", "end_turn"):  # max_tokens, refusal: this is no answer
                return f"[stopped early: {response.stop_reason}]"
            answer = "".join(b.text for b in response.content if b.type == "text").strip()
            if response.stop_reason == "end_turn" and not answer:
                # Claude can end its turn with an empty reply,
                # more often when text follows a tool result, as our facts do.
                # Sending it back doesn't help: leave it out, ask Claude to go on.
                self.messages.append({"role": "user", "content": [text_block("Please continue.")]})
                continue
            self.messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "end_turn":
                return answer
            results = [self.use_tool(b) for b in response.content if b.type == "tool_use"]
            self.messages.append({"role": "user", "content": results + self.new_facts()})
        return "[stopped: round limit reached]"

    def use_tool(self, block) -> dict:
        """Run one tool, then the hook: PostToolUse after a result, PostToolUseFailure after an error."""
        result = call_tool(block.name, block.input)
        event = {"tool_name": block.name, "tool_input": block.input, "tool_use_id": block.id}
        if result["isError"]:
            self.facts.after_tool({"hook_event_name": "PostToolUseFailure", "error": result["content"][0]["text"], **event})
        else:
            self.facts.after_tool({"hook_event_name": "PostToolUse", "tool_response": result["content"], **event})
        return {"type": "tool_result", "tool_use_id": block.id, "content": result["content"], "is_error": result["isError"]}

    def close(self, message: str) -> str:
        """The customer's last message. The reply goes out only when it agrees with the facts."""
        return closing_reply(self.send(message), self.facts, self.log)


def main() -> None:
    from backend import store
    from claude_env import get_client
    from demo.two_issues import MESSAGES, SCRIPT
    from explain import explained

    say = explained({
        1: "Claude writes a short recap of the old messages. Nothing makes sure an exact value is in it.",
        2: "Code copies exact values out of each tool's result, never out of Claude's words.",
        3: "Changed facts are added at the end, so every request holds them as they are now.",
        4: "A failed call gives no value. Write that down, or it looks as if nothing was wrong.",
        5: "Each action is saved with its reference and who does the work: the agent, or a person.",
        6: "The same field has a new value now. The facts keep both: how it is, and how it was.",
        7: "Before the last reply is sent, code compares its values with the facts.",
        8: "A reply that fails is not sent. Code writes this summary from the facts instead.",
    })
    first, second, last = MESSAGES
    for n, message in enumerate(MESSAGES, 1):
        print(f"message {n}: {message}")

    print("\nBEFORE: old messages become a recap, no case facts are sent")
    store.reset(outage="billing")
    before = Conversation(get_client(SCRIPT), send_facts=False, log=say)
    before.send(first)
    store.work_tickets()
    before.send(second)
    old_answer = before.send(last)
    # A tool's result says 47.5 where the facts say $47.50,
    # so an amount is only lost when both are missing.
    lost = [v for v in missing(before.last_request, before.facts) if v.strip("$").rstrip("0") not in before.last_request]
    print(f"missing from the last request to Claude: {', '.join(lost) or 'nothing, all of it was there'}")
    print(f"answer 3: {old_answer}")

    print("\nAFTER: the same messages, now with case facts")
    store.reset(outage="billing")
    chat = Conversation(get_client(SCRIPT), log=say)
    print(f"answer 1: {chat.send(first)}")
    print(f"\n(people finish ticket {', '.join(store.work_tickets()) or 'none'} before message 2)")
    print(f"answer 2: {chat.send(second)}\n")
    print(f"answer 3: {chat.close(last)}")

    print("\nwhat the last reply must name, in the facts block:")
    print("\n".join("  " + line for line in chat.facts.block().splitlines() if any(v in line for v in chat.facts.must_say())))
    print("\nthe BEFORE answer, put through the same check:")
    print(closing_reply(old_answer, chat.facts, say))


if __name__ == "__main__":
    main()
