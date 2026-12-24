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


# We define check_and_draft(): it returns conclusions with checked numbers, plus open questions, and how many checks it made (-> tuple[dict, int]).
def check_and_draft(client, question: str, findings: list[dict], log=quiet) -> tuple[dict, int]:
    # We start an empty list, checks, that will keep the id of every verify_fact call.
    checks = []

    # We define on_call(): run_subagent() calls it after each tool call, to count the check and log its outcome (-> None).
    def on_call(block, result: dict) -> None:
        # json.loads turns the tool's JSON content back into data.
        answer = json.loads(result["content"])

        # We append the call's id to checks, so len(checks) counts the checks.
        checks.append(block.id)

        # We set outcome to the error's message if is_error, else "found" or "NOT in the source" (two `if … else` in a row).
        outcome = answer["message"] if result["is_error"] else "found" if answer["found"] else "NOT in the source"

        # We log the tool's name, the value it checked (block.input.get('value')) and the outcome.
        log(f"[3]   {block.name} {block.input.get('value')}: {outcome}")

    #   Good practice: give the synthesis agent a narrow tool to check each number against its source before it concludes, because a model can miscopy a figure on the way.

    #   Bad practice: passing figures from one agent to the next unchecked: one miscopied digit travels into the final report, and every later step trusts it.

    # Step 3:

    # An f-string builds the prompt: the question, the order to check the numbers and then conclude, and all the findings as JSON (json.dumps).
    prompt = (f"{question} Check the numbers, then conclude.\n"
              f"<findings>{json.dumps(findings, ensure_ascii=False)}</findings>")

    # We run synthesis with run_subagent(client, SYNTHESIS, prompt, DRAFT, on_call=on_call): DRAFT asks for that JSON format, and on_call(block, result) logs and counts each check.
    result = run_subagent(client, SYNTHESIS, prompt, DRAFT, on_call=on_call)

    #   Good practice: give the agent's output a separate field for open questions, so it can hand back what it can't answer instead of writing a guess into the text.

    #   Bad practice: asking only for a draft paragraph: a question no finding answers gets a plausible guess, and the coordinator must hunt through the text for gaps.

    # Step 4:

    # We log the draft.
    log(f"[4] draft: {result['draft']}")

    # We log how many open questions synthesis handed back in their own field.
    log(f"[4] open questions: {len(result['open_questions'])}")

    # We return the result and len(checks), the number of verify_fact calls: each is a round trip through the coordinator that synthesis saved by checking itself.
    return result, len(checks)
