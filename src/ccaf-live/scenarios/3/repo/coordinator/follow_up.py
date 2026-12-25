"""
New research goes through the coordinator, not through synthesis.

  - web-search answers each open question.
  - Then synthesis starts again with the answers.
"""

from __future__ import annotations

from subagents.runner import quiet, run_subagent
from subagents.search import WEB_SEARCH
from subagents.synthesis import check_and_draft


# follow_up(): sends a draft's open questions to web-search, then has synthesis write the draft again with the answers.
#   def follow_up(...)   makes a function with this name; main() in
#                        tools/scoped.py and the tests call it
#   client               the connection to the model
#   question: str        input: the question the draft answers
#   draft: dict          input: synthesis's draft, with "draft" and
#                        "open_questions": ["Do residents over 70 ..."]
#   log=quiet            where the log goes; quiet writes it nowhere
#   -> tuple[dict, int]  returns the new draft and the number of checks
def follow_up(client, question: str, draft: dict, log=quiet) -> tuple[dict, int]:
    # We start an empty list, answers, for web-search's answers.
    answers = []

    # We go through every open question of the draft, one by one.
    for open_question in draft["open_questions"]:
        #   Good practice: send new research to the search subagent, and keep the synthesis agent without a search tool, so each agent sticks to the one job it was made for.

        #   Bad practice: letting the agent that combines findings search for itself when a gap turns up: it drifts off its one job, and the coordinator no longer knows what was researched.

        # Step 5:

        # We log the open question that goes to web-search: "[5] to web-search: Do residents over 70 know ...".
        log(f"[5] to web-search: {open_question}")

        # run_subagent() runs web-search on the open question alone, and append keeps its answer in answers for synthesis.
        #   run_subagent(client, WEB_SEARCH, ...)  web-search's last message
        #   answers.append(...)                    adds it at the end
        answers.append(run_subagent(client, WEB_SEARCH, open_question))

        # We log that answer, the last one in the list (answers[-1]).
        log(f"[5] -> {answers[-1]}")

    # If answers is empty (the draft had no open question), there is nothing to research, so we return the draft as it is, with 0 checks.
    if not answers:
        return draft, 0

    #   Good practice: when you run a subagent again, put its earlier draft back into the new prompt; each run starts blank, so whatever you leave out is gone.

    #   Bad practice: restarting synthesis with only the new answer: the corrected numbers and sources of its first draft are lost, and it may repeat the old mistakes.

    # Step 6:

    # We start findings with synthesis's own earlier draft, marked as "your first draft".
    findings = [{"claim": draft["draft"], "from": "your first draft"}]

    # Each web-search answer joins it as a finding from web-search.
    #   [{...} for answer in answers]  a short for loop: one dict per answer
    #   "from": "web-search"           who found it
    #   +=                             adds the new list at the end
    findings += [{"claim": answer, "from": "web-search"} for answer in answers]

    # We log that synthesis starts again with its draft and the new findings.
    log(f"[6] synthesis starts again: its draft + {len(answers)} new finding(s)")

    # check_and_draft() runs synthesis on all the findings, so the new draft can use the new answers; we return its draft and its number of checks.
    return check_and_draft(client, question, findings, log)
