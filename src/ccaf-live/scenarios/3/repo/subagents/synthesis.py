"""S3.3 · The synthesis subagent: combines findings, checks its own numbers, hands back what it can't answer"""

from __future__ import annotations

import json

from subagents.runner import Subagent, quiet, run_subagent
from tools.schema import TEXT, json_format
from tools.scoped import TOOLS_FOR

SYNTHESIS = Subagent(
    name="synthesis",
    description="Combines findings into conclusions. It can't search: give it every finding in full.",
    prompt="You combine the findings in your prompt. Use nothing else. Check every number with verify_fact first, and "
           "correct it if the source says otherwise. Keep the source of every claim. When sources disagree, keep both "
           "values and say how they were measured.",
    tools=TOOLS_FOR["synthesis"])

DRAFT = json_format(
    draft={"type": "string", "description": "Conclusions, 2-4 sentences, with urls"},
    open_questions={"type": "array", "items": TEXT,
                    "description": "What the findings can't answer and needs new research. Empty if nothing."})


def check_and_draft(client, question: str, findings: list[dict], log=quiet) -> tuple[dict, int]:
    """Conclusions with checked numbers, plus open questions. Also returns how many checks it made."""
    checks = []

    def on_call(block, result: dict) -> None:
        answer = json.loads(result["content"])
        checks.append(block.id)
        outcome = answer["message"] if result["is_error"] else "found" if answer["found"] else "NOT in the source"
        log(f"[3]   {block.name} {block.input.get('value')}: {outcome}")

    # Step 3: Synthesis checks its own numbers, without leaving its loop and without the coordinator.
    prompt = (f"{question} Check the numbers, then conclude.\n"
              f"<findings>{json.dumps(findings, ensure_ascii=False)}</findings>")
    result = run_subagent(client, SYNTHESIS, prompt, DRAFT, on_call=on_call)

    # Step 4: What a quick check can't settle comes back as a question, in a field of its own. Synthesis
    # doesn't guess, and the coordinator doesn't have to spot the question inside a paragraph.
    log(f"[4] draft: {result['draft']}")
    log(f"[4] open questions: {len(result['open_questions'])}")
    return result, len(checks)
