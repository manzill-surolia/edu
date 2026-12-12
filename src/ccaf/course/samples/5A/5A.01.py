"""5A.01 · How the Context Window Works — Tokens, Limits, and Tradeoffs

Problem: A bike-shop staff assistant keeps one growing conversation, and
everything in a request shares one context window: the system prompt, the tools,
every earlier turn, and the reply still to be written (thinking included). Sent
blindly, a request overflows in one of two ways: the reply hits max_tokens and is
cut off, or the input won't fit and the API rejects it.

Solution: Read the window and the output cap from the Models API instead of a
table copied into the code, count each request with count_tokens before sending
it, and cap max_tokens to the room that is left, refusing a request whose input
alone doesn't fit. The demo then shows both overflows: a long reply cut off at
max_tokens=300, and the same conversation refused before sending against a
pretend 200-token window.

Flow:
  Setup:     read limits from Models API -> print window and output cap
  Each turn: count input tokens -> input fits? -> cap max_tokens -> send, print usage -> flag cut-off reply ↺
  Overflows: long answer, max_tokens=300 -> reply cut off -> pretend 200-token window -> refused before sending

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# The Anthropic SDK: the client that reads model limits, counts tokens and sends messages.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The system prompt is part of every request, so it counts against the window too.
SYSTEM = "You answer questions from bike-shop staff. Be brief."


# Step 1: ask the Models API for this model's input window and output cap.
def limits() -> tuple[int, int]:
    """LIMITS come from the Models API, not from a table copied into the code."""
    info = client.models.retrieve(MODEL)
    return info.max_input_tokens, info.max_tokens  # (window, output cap)


# The preflight check: count the request before sending it, and size max_tokens to
# whatever room the input leaves in the window.
def preflight(messages: list, max_tokens: int, window: int) -> int:
    """Count before sending. Returns a max_tokens that fits, or raises."""
    # Step 3: count_tokens measures the system prompt plus the whole history,
    # without generating anything.
    used = client.messages.count_tokens(model=MODEL, system=SYSTEM,
                                        messages=messages).input_tokens
    # Step 4: does the input fit? If not, refuse here instead of sending it.
    if used >= window:  # OVERFLOW: the input alone doesn't fit
        raise OverflowError(f"input is {used:,} tokens; the window is {window:,}")
    room = window - used  # what is left for the reply, thinking included
    # Show how much of the window this request already uses.
    print(f"  preflight: {used:,} input tokens ({used / window:.2%} of the window), "
          f"{room:,} left for the reply")
    # Step 5: never ask for more output than the window can still hold.
    return min(max_tokens, room)  # INPUT + OUTPUT share the window


# Sends one turn: preflight, call the API, keep the reply, and report the usage and
# how the reply ended.
def send(messages: list, max_tokens: int, window: int) -> str:
    max_tokens = preflight(messages, max_tokens, window)  # Steps 3-5
    # Step 6: send the request with the capped max_tokens.
    try:
        response = client.messages.create(
            model=MODEL, max_tokens=max_tokens, system=SYSTEM, messages=messages,
            output_config={"effort": "low"})  # low effort: fewer tokens spent thinking
    except anthropic.BadRequestError as e:
        # The server's own check ("prompt is too long"), if a count was skipped.
        raise OverflowError(f"rejected by the API: {e.message}") from e
    # Keep the reply in the history: the next turn's input includes it.
    messages.append({"role": "assistant", "content": response.content})
    u = response.usage
    # Print what the request actually used, and why it stopped.
    print(f"  usage: {u.input_tokens:,} in, {u.output_tokens:,} out (thinking is "
          f"billed as output), stop_reason={response.stop_reason}")
    # Keep only the text blocks; thinking blocks are not shown.
    text = "".join(b.text for b in response.content if b.type == "text")
    # Step 7: flag a reply that was cut off, and say which limit cut it.
    if response.stop_reason == "max_tokens":  # the reply hit its own cap
        text += " [...cut off at max_tokens]"
    elif response.stop_reason == "model_context_window_exceeded":  # the window filled up
        text += " [...cut off: the context window is full]"
    return text or "(no text: thinking used the whole budget)"


# The demo: two normal turns, one reply cut off at max_tokens, and one request
# refused before it is sent.
if __name__ == "__main__":
    # Step 1: read the limits once, from the API.
    window, output_cap = limits()
    # Step 2: print the window and the output cap.
    print(f"{MODEL}: {window:,}-token window, up to {output_cap:,} output tokens")
    messages = []  # the conversation history, shared by every turn below
    # Two ordinary turns. The history grows, so each preflight counts more tokens.
    for question in ("Which battery size suits a 30 km e-bike commute?",
                     "And if the route has 400 m of climbing each way?"):
        messages.append({"role": "user", "content": question})  # the new question
        print(f"\n> {question}")
        print(send(messages, max_tokens=4000, window=window))  # ↺ steps 3-7 per turn

    # Step 8: ask for a long answer with a tiny max_tokens.
    question = "Write a complete maintenance guide for a mid-drive e-bike."
    messages.append({"role": "user", "content": question})
    print(f"\n> {question}  (max_tokens=300)")
    # Step 9: the reply is cut off; print its tail to show where it stopped.
    print(send(messages, max_tokens=300, window=window)[-300:])

    # Step 10: a pretend 200-token window. A 1M-token request is expensive to build
    # just to watch it fail, so the preflight runs against a tiny window instead.
    messages.append({"role": "user", "content": "Now summarise everything so far."})
    print("\n> The same conversation against a pretend 200-token window:")
    try:
        send(messages, max_tokens=4000, window=200)  # the preflight raises OverflowError
    except OverflowError as e:
        # Step 11: refused by the preflight, before anything was sent.
        print(f"  refused before sending: {e}")
