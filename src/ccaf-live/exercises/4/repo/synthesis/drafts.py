"""
Asks the synthesis subagent for a draft, checks it, and asks once more.

What counts as wrong is up to the caller:
  - findings/attribution.py checks the links to the sources,
  - synthesis/conflicts.py adds its rules about disagreement.
"""

from __future__ import annotations

import json

from coordinator.loop import json_format, read_json
from subagents.runner import run_subagent


#   Good practice: put the complete findings in the subagent's prompt, inside tags such as <findings> so Claude reads them as data, and send them again on a retry.

#   Bad practice: sending only ids, or "see above", to a subagent with no tools: it has nothing to work from, so it invents details or answers vaguely.

def synthesise(client, question: str, findings: dict, instructions: str, schema: dict,
               find_problems) -> list[tuple[list, list]]:
    """Returns every draft with its problems: one draft, or two when the first one had any."""
    # Step 4:

    brief = f"Question: {question}\n{instructions}\n<findings>\n{json.dumps(findings, indent=1)}\n</findings>"
    # drafts collects each draft with its problems. The first prompt is the brief itself.
    drafts, prompt = [], brief
    # At most two drafts: the first one, and one more when find_problems(statements, findings) found anything in it.
    for _ in range(2):
        # run_subagent(client, "synthesis", prompt, output_config) runs synthesis in a fresh conversation, its reply in the shape of schema.
        output = run_subagent(client, "synthesis", prompt, output_config=json_format(schema))
        statements = read_json(output)["statements"]
        # find_problems is the caller's check, such as citation_problems(statements, findings). A draft without problems ends the loop.
        drafts.append((statements, find_problems(statements, findings)))
        if not drafts[-1][1]:
            break
        # A new call is a new context, so the second prompt holds the findings again, the last draft, and what is wrong with it.
        prompt = f"{brief}\nYour last draft:\n{output}\nFix these problems:\n- " + "\n- ".join(drafts[-1][1])
    return drafts
