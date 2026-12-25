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

# One draft: its statements, and the problems found in them.
Draft = tuple[list, list]

# Every draft of one synthesis, in the order they were asked for.
Drafts = list[Draft]


#   Good practice: put the complete findings in the subagent's prompt, inside tags such as <findings> so the model reads them as data, and send them again on a retry.

#   Bad practice: sending only ids, or "see above", to a subagent with no tools: it has nothing to work from, so it invents details or answers vaguely.

# synthesise(): asks synthesis for a draft, checks it, and asks once more when it has problems.
#   def synthesise(...)  makes a function with this name; combine()
#                        in synthesis/conflicts.py, main() in
#                        findings/attribution.py and tests call it
#   client               the connection to the model
#   question: str        input: what was researched, "What does
#                        working from home change: ..."
#   findings: dict       input: the checked findings by id, "F1" to "F5"
#   instructions: str    input: how to combine them, "Combine
#                        these findings into one statement ..."
#   schema: dict         input: the shape of the reply, STATUS_SCHEMA
#   find_problems        input: the caller's check,
#                        citation_problems or report_problems
#   -> Drafts            returns every draft with its problems: one,
#                        or two when the first one had any
def synthesise(client, question: str, findings: dict, instructions: str, schema: dict,
               find_problems) -> Drafts:
    # Step 4:

    # The brief holds the question, the instructions and every finding whole, written out by json.dumps() inside <findings> tags.
    brief = f"Question: {question}\n{instructions}\n<findings>\n{json.dumps(findings, indent=1)}\n</findings>"

    # drafts starts empty and collects each draft with its problems.
    drafts = []

    # The first prompt is the brief itself.
    prompt = brief

    # At most two drafts (range(2)): the first one, and one more when find_problems(statements, findings) found anything in it.
    for _ in range(2):
        # run_subagent(client, "synthesis", prompt, output_config) runs synthesis in a fresh conversation, its reply in the shape of schema.
        output = run_subagent(client, "synthesis", prompt, output_config=json_format(schema))

        # read_json(output) turns the reply into a dict, and we take its list of statements.
        statements = read_json(output)["statements"]

        # find_problems is the caller's check, such as citation_problems(statements, findings); the draft and its problems go into drafts as a pair.
        #   find_problems(...)  its problems: ["F3 is not used ..."]
        #   (statements, ...)   a pair: the draft, its problems
        drafts.append((statements, find_problems(statements, findings)))

        # A draft without problems (drafts[-1][1] is empty) ends the loop with break.
        if not drafts[-1][1]:
            break

        # A new call is a new context, so the second prompt holds the findings again, the last draft, and what is wrong with it, one problem per line.
        #   f"{brief}...{output}..."    the brief, then the last reply
        #   "\n- ".join(drafts[-1][1])  the last problems, one a line
        prompt = f"{brief}\nYour last draft:\n{output}\nFix these problems:\n- " + "\n- ".join(drafts[-1][1])

    # We return every draft with its problems; the last one is the one to use.
    return drafts
