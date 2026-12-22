"""
Graders for the 11-evals harness (supporting file for topic 3.11).

Two kinds of grader, in the order you should reach for them:

  1. Code-based grader (exact_label)
     Deterministic, free, instant. Use it whenever the right answer can be
     checked by code: a label, a number, a JSON field, a regex.

  2. Model-based grader (rubric_grade)
     A second model call that scores free text against a written rubric.
     Use it for qualities code cannot check (tone, completeness, whether an
     explanation is faithful to a source). Make it reliable:
       - give a concrete rubric and ask for a fixed output (PASS/FAIL plus a
         one-line reason) using structured outputs;
       - grade one criterion per call when criteria are independent;
       - spot-check the grader against human labels before trusting it.
"""
import os

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")


def exact_label(output: str, expected: str) -> bool:
    # Normalise trivially (case, whitespace); anything else is a real miss.
    return output.strip().lower() == expected.strip().lower()


RUBRIC_SCHEMA = {
    "type": "object",
    "properties": {"verdict": {"type": "string", "enum": ["PASS", "FAIL"]},
                   "reason": {"type": "string"}},
    "required": ["verdict", "reason"],
    "additionalProperties": False,
}


def rubric_grade(client, answer: str, rubric: str) -> dict:
    """
    Ask a model to judge `answer` against `rubric`.

    The grader sees the rubric, not the original prompt's hidden intent, and
    must return {"verdict": "PASS"|"FAIL", "reason": "..."}; the schema makes
    the result machine-readable so it can be aggregated like any other score.
    """
    import json

    resp = client.messages.create(
        model=MODEL,
        max_tokens=512,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": RUBRIC_SCHEMA}},
        messages=[{"role": "user", "content":
                   f"<rubric>\n{rubric}\n</rubric>\n<answer>\n{answer}\n</answer>\n"
                   "Judge the answer strictly against the rubric."}],
    )
    if resp.stop_reason != "end_turn":
        return {"verdict": "FAIL", "reason": f"grader stopped: {resp.stop_reason}"}
    return json.loads(next(b.text for b in reversed(resp.content) if b.type == "text"))


def offline_rubric_grade(answer: str, rubric: str) -> dict:
    # A stand-in used by --offline: passes when the answer is non-empty and short.
    ok = 0 < len(answer.split()) <= 25
    return {"verdict": "PASS" if ok else "FAIL", "reason": "length heuristic (offline stand-in)"}
