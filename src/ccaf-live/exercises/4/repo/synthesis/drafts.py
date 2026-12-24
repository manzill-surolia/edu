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


#   Good practice: put the complete findings in the subagent's prompt, inside tags such as <findings> so the model reads them as data, and send them again on a retry.

#   Bad practice: sending only ids, or "see above", to a subagent with no tools: it has nothing to work from, so it invents details or answers vaguely.

# We define synthesise(): it asks synthesis for a draft and checks it, and returns every draft with its problems (-> list): one draft, or two when the first one had any.
def synthesise(client, question: str, findings: dict, instructions: str, schema: dict,
               find_problems) -> list[tuple[list, list]]:
    # Step 4:

    # The brief holds the question, the instructions and every finding whole, written out by json.dumps() inside <findings> tags.
    brief = f"Question: {question}\n{instructions}\n<findings>\n{json.dumps(findings, indent=1)}\n</findings>"

    # drafts collects each draft with its problems. The first prompt is the brief itself.
    drafts, prompt = [], brief

    # At most two drafts (range(2)): the first one, and one more when find_problems(statements, findings) found anything in it.
    for _ in range(2):
        # run_subagent(client, "synthesis", prompt, output_config) runs synthesis in a fresh conversation, its reply in the shape of schema.
        output = run_subagent(client, "synthesis", prompt, output_config=json_format(schema))

        # read_json(output) turns the reply into a dict, and we take its list of statements.
        statements = read_json(output)["statements"]

        # find_problems is the caller's check, such as citation_problems(statements, findings); the draft and its problems go into drafts as a pair.
        drafts.append((statements, find_problems(statements, findings)))

        # A draft without problems (drafts[-1][1] is empty) ends the loop with break.
        if not drafts[-1][1]:
            break

        # A new call is a new context, so the second prompt holds the findings again, the last draft, and what is wrong with it, one problem per line.
        prompt = f"{brief}\nYour last draft:\n{output}\nFix these problems:\n- " + "\n- ".join(drafts[-1][1])

    # We return every draft with its problems; the last one is the one to use.
    return drafts
