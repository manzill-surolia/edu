"""
New research goes through the coordinator, not through synthesis.

  - web-search answers each open question.
  - Then synthesis starts again with the answers.
"""

from __future__ import annotations

from subagents.runner import quiet, run_subagent
from subagents.search import WEB_SEARCH
from subagents.synthesis import check_and_draft


def follow_up(client, question: str, draft: dict, log=quiet) -> tuple[dict, int]:
    """One round of research for a draft's open questions. Returns the new draft, and how many checks it made."""
    answers = []
    for open_question in draft["open_questions"]:
        # Step 5: Send the open question to the subagent whose job it is.
        #   Why: synthesis never gets the search tool, however useful right now.
        #   - The coordinator is this code here.
        log(f"[5] to web-search: {open_question}")
        answers.append(run_subagent(client, WEB_SEARCH, open_question))
        log(f"[5] -> {answers[-1]}")
    if not answers:
        return draft, 0

    # Step 6: Start synthesis again with the answers and its own draft.
    #   Why: it remembers nothing of its first run.
    #   - In the draft the numbers are already corrected, each with its url.
    findings = [{"claim": draft["draft"], "from": "your first draft"}]
    findings += [{"claim": answer, "from": "web-search"} for answer in answers]
    log(f"[6] synthesis starts again: its draft + {len(answers)} new finding(s)")
    return check_and_draft(client, question, findings, log)
