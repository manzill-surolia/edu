"""
New research goes through the coordinator, not through synthesis.

  - web-search answers each open question.
  - Then synthesis starts again with the answers.
"""

from __future__ import annotations

from subagents.runner import quiet, run_subagent
from subagents.search import WEB_SEARCH
from subagents.synthesis import check_and_draft


# We define follow_up(): it runs one round of research for a draft's open questions and returns the new draft and how many checks it made (-> tuple[dict, int]).
def follow_up(client, question: str, draft: dict, log=quiet) -> tuple[dict, int]:
    # We start an empty list, answers, for web-search's answers.
    answers = []

    # We go through every open question of the draft, one by one.
    for open_question in draft["open_questions"]:
        #   Good practice: send new research to the search subagent, and keep the synthesis agent without a search tool, so each agent sticks to the one job it was made for.

        #   Bad practice: letting the agent that combines findings search for itself when a gap turns up: it drifts off its one job, and the coordinator no longer knows what was researched.

        # Step 5:

        # We log the open question that goes to web-search.
        log(f"[5] to web-search: {open_question}")

        # run_subagent(client, WEB_SEARCH, open_question) returns web-search's answer, and append keeps it in answers for synthesis.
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

    # Each web-search answer joins it as a finding from web-search (the brackets are a short for loop; `+=` adds the new list to the end).
    findings += [{"claim": answer, "from": "web-search"} for answer in answers]

    # We log that synthesis starts again with its draft and the new findings.
    log(f"[6] synthesis starts again: its draft + {len(answers)} new finding(s)")

    # check_and_draft(client, question, findings, log) runs synthesis on all of them, so the new draft can use the new answers; we return its draft and its number of checks.
    return check_and_draft(client, question, findings, log)
