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


# check_and_draft(): runs synthesis on the findings and returns its conclusions with checked numbers, its open questions, and how many checks it made.
#   def check_and_draft(...)  makes a function with this name; main() in
#                             tools/scoped.py and follow_up() in
#                             coordinator/follow_up.py run it
#   client                    the connection to the model
#   question: str             input: the research question: "Which
#                             measures work, and do older residents
#                             get help?"
#   findings: list[dict]      input: the findings, each a claim and its
#                             url: {"claim": "Ambulance calls fell from
#                             412 to 289", "url": "https://..."}
#   log=quiet                 where the log goes; quiet writes it nowhere
#   -> tuple[dict, int]       returns two things: the draft and its open
#                             questions, then the number of checks: 4
def check_and_draft(client, question: str, findings: list[dict], log=quiet) -> tuple[dict, int]:
    # We start an empty list, checks, that will keep the id of every verify_fact call.
    checks = []

    # on_call(): run_subagent() calls it after each tool call, to count the check and log its outcome.
    #   def on_call(...)  makes a function inside check_and_draft(), so it
    #                     can reach checks and log
    #   block             input: the tool call: verify_fact with "value":
    #                     "289"
    #   result: dict      input: the tool result, with "content" and
    #                     "is_error"
    #   -> None           returns nothing: it adds to checks and logs
    def on_call(block, result: dict) -> None:
        # json.loads turns the tool's JSON content back into data.
        answer = json.loads(result["content"])

        # We append the call's id to checks, so len(checks) counts the checks.
        checks.append(block.id)

        # If the tool failed (result["is_error"]), the outcome is the error's message.
        if result["is_error"]:
            outcome = answer["message"]
        elif answer["found"]:
            # If not, and the value was found in the source, the outcome is "found".
            outcome = "found"
        else:
            # If not, the value is not in the source: this is the copying mistake the check is there to catch.
            outcome = "NOT in the source"

        # We log the tool's name, the value it checked and the outcome: "verify_fact 289: NOT in the source".
        #   block.input.get('value')  the value in the call's input: "289"
        log(f"[3]   {block.name} {block.input.get('value')}: {outcome}")

    #   Good practice: give the synthesis agent a narrow tool to check each number against its source before it concludes, because a model can miscopy a figure on the way.

    #   Bad practice: passing figures from one agent to the next unchecked: one miscopied digit travels into the final report, and every later step trusts it.

    # Step 3:

    # We build the prompt: the question, the order to check the numbers and then conclude, and all the findings as JSON.
    #   (f"..." f"...")            two texts in brackets, glued into one
    #   json.dumps(findings, ...)  the findings written as JSON text
    #   ensure_ascii=False         keeps "°C" as it is, not as "\u00b0C"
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
