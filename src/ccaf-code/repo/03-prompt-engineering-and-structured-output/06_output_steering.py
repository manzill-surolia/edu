"""
Topic 3.6 · Prefilling, output steering, and format anchoring
Domain 3 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - What prefill is: ending the request with a partial assistant message
    (for example "{") so the model continues from it, skipping preamble and
    locking the format.
  - Why prefill no longer works on current models, and what replaces it.
  - Other steering tools: format anchors in the instructions, stop
    sequences, tagged output, and structured outputs.

KEY IDEAS
  - IMPORTANT, CURRENT API: a last-turn assistant prefill returns HTTP 400
    on current models (Opus 5.6 / 5.5 / 5, Sonnet 5.x, Haiku 5.5, Fable).
    The exam may still describe prefill; know what it did, and know the
    modern replacement:
      * strict JSON        -> structured outputs (output_config.format or
                              client.messages.parse, topic 3.9)
      * "no preamble"      -> say so in the system prompt, with the reason
      * a fixed skeleton   -> show the exact template to fill in (anchor)
      * stop after a part  -> ask for tags, or set stop_sequences
  - Format anchoring: the model mirrors the shape you show it. A literal
    template with placeholders anchors better than a prose description.
  - Distractors: "prefill { to guarantee valid JSON" (rejected today, and it
    never guaranteed validity); "raise temperature to vary the format".

RUN
  python 06_output_steering.py --offline   # shows the requests, tests the anchor parser
  python 06_output_steering.py
"""
import os
import re
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

REVIEW = "Battery lasts two days, camera is weak in low light, price is fair."

# ---------------------------------------------------------------------------
# LEGACY prefill, shown only so you recognise it. The final message has the
# assistant role and a partial answer. On older models the reply continued
# from "{". On current models this exact request is rejected with a 400.
# ---------------------------------------------------------------------------
LEGACY_PREFILL_REQUEST = {
    "model": "an-older-model",
    "max_tokens": 512,
    "messages": [
        {"role": "user", "content": f"Extract pros and cons as JSON: {REVIEW}"},
        {"role": "assistant", "content": "{"},  # <- the prefill; 400 on current models
    ],
}

# ---------------------------------------------------------------------------
# Modern replacement 1: format anchoring in the instructions.
#   - The system prompt removes preamble ("start directly with PROS:") and
#     explains why (a parser reads it).
#   - The user turn shows the literal skeleton. The model mirrors it.
#   - stop_sequences ends generation at a marker, so nothing trails after.
# ---------------------------------------------------------------------------
ANCHORED_REQUEST = {
    "model": MODEL,
    "max_tokens": 512,
    "system": "Your reply is read by a parser, not a person. Start directly with "
              "'PROS:' and write nothing before it or after 'END'.",
    "stop_sequences": ["END"],
    "messages": [{
        "role": "user",
        "content": f"<review>{REVIEW}</review>\n\nFill in this template exactly:\n"
                   "PROS:\n- <pro>\nCONS:\n- <con>\nEND",
    }],
}

# ---------------------------------------------------------------------------
# Modern replacement 2: structured outputs. When the format must be machine-
# valid JSON, constrain decoding to a schema instead of steering by text.
# Topic 3.9 covers this in depth.
# ---------------------------------------------------------------------------
SCHEMA_REQUEST = {
    "model": MODEL,
    "max_tokens": 512,
    "messages": [{"role": "user", "content": f"Extract pros and cons: {REVIEW}"}],
    "output_config": {"format": {"type": "json_schema", "schema": {
        "type": "object",
        "properties": {"pros": {"type": "array", "items": {"type": "string"}},
                       "cons": {"type": "array", "items": {"type": "string"}}},
        "required": ["pros", "cons"],
        "additionalProperties": False,
    }}},
}


def parse_anchored(text: str) -> dict:
    """Read the PROS/CONS template back into a dict. Fails loudly if the anchor was ignored."""
    m = re.search(r"PROS:\s*(.*?)\s*CONS:\s*(.*)", text, re.S)
    if not m:
        raise ValueError("reply did not follow the template")

    def bullets(s):
        return [line[2:].strip() for line in s.splitlines() if line.startswith("- ")]

    return {"pros": bullets(m.group(1)), "cons": bullets(m.group(2))}


def main() -> None:
    offline = "--offline" in sys.argv or not os.environ.get("ANTHROPIC_API_KEY")
    print("Legacy prefill (do not send to a current model):", LEGACY_PREFILL_REQUEST["messages"][-1])
    if offline:
        scripted = "PROS:\n- two-day battery\n- fair price\nCONS:\n- weak low-light camera\n"
        print("anchored parse:", parse_anchored(scripted))
        return
    import json

    import anthropic

    client = anthropic.Anthropic()
    a = client.messages.create(**ANCHORED_REQUEST)
    print("stop_reason:", a.stop_reason)  # "stop_sequence" when END was reached
    print("anchored:", parse_anchored("".join(b.text for b in a.content if b.type == "text")))

    s = client.messages.create(**SCHEMA_REQUEST)
    if s.stop_reason == "end_turn":
        print("schema:", json.loads(next(b.text for b in reversed(s.content) if b.type == "text")))
    else:
        print("no usable output:", s.stop_reason)


if __name__ == "__main__":
    main()
