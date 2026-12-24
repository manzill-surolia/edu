"""
The synthesis subagent: it combines the findings into conclusions.

  - The subagent that synthesizes findings of the other subagents.
  - It checks its own numbers with verify_fact.
  - It hands back what it can't answer, as open questions.
"""

from __future__ import annotations

import json

from subagents.runner import Subagent, quiet, run_subagent
from tools.schema import TEXT, json_format
from tools.scoped import TOOLS_FOR

# The synthesis subagent: it gets every finding in its prompt and only the narrow verify_fact tool.
# Run as run_subagent(client, SYNTHESIS, prompt, DRAFT, on_call=on_call) in check_and_draft() below,
# and with CONCLUSIONS_AND_GAPS in place of DRAFT in coordinator/pipeline.py.
# In Claude Code it is .claude/agents/synthesis.md; in the Agent SDK, an AgentDefinition.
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

    # Step 3: Let synthesis check its own numbers in its own loop, with a verify_fact tool for the synthesis agent.
    #
    #   A finding says ambulance calls fell from 412 to 289, but the heat plan says 298: a copying mistake that synthesis can catch by itself, by checking each number against its source before it concludes.
    #
    #   Good practice: give the synthesis agent a narrow tool to check each number against its source before it concludes, because a model can miscopy a figure on the way.
    #   Bad practice: passing figures from one agent to the next unchecked: one miscopied digit travels into the final report, and every later step trusts it.
    #
    #   So synthesis gets every finding in full in its prompt and runs with verify_fact in its own loop: check_and_draft(client, question, findings, log) starts it.
    # The findings go into the prompt in full, as JSON inside <findings> tags: a subagent knows only what its prompt says.
    prompt = (f"{question} Check the numbers, then conclude.\n"
              f"<findings>{json.dumps(findings, ensure_ascii=False)}</findings>")
    # run_subagent(client, SYNTHESIS, prompt, DRAFT, on_call=on_call) asks for the DRAFT format, and on_call(block, result) logs and counts each check.
    result = run_subagent(client, SYNTHESIS, prompt, DRAFT, on_call=on_call)

    # Step 4: Prepare for routing complex cases through the coordinator: return what a check can't settle as a question.
    #
    #   Whether residents over 70 know where their nearest cooling centre is can't be checked in any finding synthesis holds: it needs new research, and a guess written into the draft would read like a fact.
    #
    #   Good practice: give the agent's output a separate field for open questions, so it can hand back what it can't answer instead of writing a guess into the text.
    #   Bad practice: asking only for a draft paragraph: a question no finding answers gets a plausible guess, and the coordinator must hunt through the text for gaps.
    #
    #   So the DRAFT format has an open_questions field of its own beside the draft, which the coordinator reads without hunting through a paragraph: check_and_draft(client, question, findings, log) returns both.
    # The log shows the draft and how many open questions came back in their own field.
    log(f"[4] draft: {result['draft']}")
    log(f"[4] open questions: {len(result['open_questions'])}")
    # len(checks) is the number of verify_fact calls: each is a round trip through the coordinator that synthesis saved by checking itself.
    return result, len(checks)
