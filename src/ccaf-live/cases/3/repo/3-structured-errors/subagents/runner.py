"""
The loop that runs one subagent, and what the coordinator gets from it.

Claude searches and writes down what the documents say.
  - Everything about a failure comes from the recorded searches.
  - So a subagent can't forget to mention one,
    and can't turn one into "nothing found".
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from claude_env import MODEL
from subagents.search import SEARCH_TOOL, Search, call_tool, quiet, spans, structured_error

AGENTS = Path(__file__).resolve().parents[1] / ".claude" / "agents"
MAX_ROUNDS = 8  # safety net only


def system_prompt(name: str) -> str:
    """The text of .claude/agents/<name>.md below its fields. Claude Code uses the same file."""
    return re.split(r"^---\n", (AGENTS / f"{name}.md").read_text(encoding="utf-8"), maxsplit=2, flags=re.M)[2].strip()


@dataclass
class HandOver:
    """What one subagent brings back."""
    findings: str = ""  # what the documents say, in Claude's words
    searches: list[Search] = field(default_factory=list)

    @property
    def error(self) -> dict | None:
        """The last failure that no later search has solved."""
        reached = {year for search in self.searches for year in search.reached}
        failed = [s.error for s in self.searches if s.error and (not s.years or set(s.years) - reached)]
        return failed[-1] if failed else None

    def as_result(self) -> dict:
        documents = [d["title"] for s in self.searches for d in s.documents]
        return {**(self.error or {"isError": False, "documents": documents}), "findings": self.findings}


# run_subagent(): runs one subagent in a conversation of its own, where task is all it knows.
#   def run_subagent(...)  makes a function with this name; Research.work()
#                          in coordinator/research.py calls it
#   client                 the connection to the model
#   section: str           input: the section it searches, "guidance"
#   task: str              input: its whole task, "Search the register..."
#   log=quiet              where the log goes; quiet writes it nowhere
#   -> HandOver            returns what it brings back: findings, searches
def run_subagent(client, section: str, task: str, log=quiet) -> HandOver:
    # The conversation starts with the task as one user message.
    messages = [{"role": "user", "content": task}]

    # done starts as an empty HandOver: no findings, no searches yet.
    done = HandOver()

    # text starts empty: it will hold what the subagent writes down.
    text = ""

    # wrong_call starts empty: it will hold the failure_description of a wrong tool call.
    wrong_call = ""

    # The request holds the model, the most tokens of a reply, the system prompt and the one search tool.
    #   "model": MODEL                      which model answers
    #   "max_tokens": 16000                 the reply's upper limit
    #   system_prompt("document-analysis")  from .claude/agents/
    #   "tools": [SEARCH_TOOL]              search_documents only
    request = {"model": MODEL, "max_tokens": 16000, "system": system_prompt("document-analysis"), "tools": [SEARCH_TOOL]}

    # We go round at most MAX_ROUNDS (8) times, a safety net only.
    for _ in range(MAX_ROUNDS):
        # We send the request and the messages so far to the model with client.messages.create().
        #   **request          each key of request, as a named argument
        #   messages=messages  the whole conversation so far
        response = client.messages.create(**request, messages=messages)

        # If the reply has content, we add it to the conversation as the assistant's message.
        if response.content:
            messages.append({"role": "assistant", "content": response.content})

        # If the model asked for tools (stop_reason "tool_use"), we run them.
        if response.stop_reason == "tool_use":
            # results will hold one tool result per call.
            results = []

            # We go through the blocks of the reply, in their order.
            for block in response.content:
                # If the block is not a tool call (its type is not "tool_use"), we skip it (continue).
                if block.type != "tool_use":
                    continue

                # call_tool() runs the call: it gives the Search, or None when the call was wrong, and the result for the model.
                #   search, result = ...  fills two names
                #   block.name            "search_documents"
                #   block.input           {"source": "register", ...}
                search, result = call_tool(section, block.name, block.input, log)

                # If a search ran, we record it in done.searches.
                if search:
                    done.searches.append(search)
                else:
                    # If not, the call was wrong, and we keep its failure_description in wrong_call.
                    wrong_call = result["failure_description"]

                # Each result goes back as a tool_result with the call's id, the result as JSON text (json.dumps) and its isError.
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(result), "is_error": result["isError"]})

            # All the tool results go back in one user message.
            messages.append({"role": "user", "content": results})

            # continue starts the next round at once.
            continue

        # A reply that was cut off or refused (any stop_reason but "end_turn") is not a hand-over, whatever it says, so the loop ends.
        if response.stop_reason != "end_turn":
            break

        # We start text_parts as an empty list: the text blocks of the reply.
        text_parts = []

        # We go through the blocks of the reply, in their order.
        for block in response.content:
            # If the block is text, we add its text to text_parts.
            if block.type == "text":
                text_parts.append(block.text)

        # We join the text parts into one text, with nothing between them.
        joined = "".join(text_parts)

        # We take away the spaces and line breaks at both ends (strip).
        text = joined.strip()

        # If there is text, the subagent has written down what the documents say, and the loop ends.
        if text:
            break

        # After an empty reply, we ask the subagent to go on and write down what the documents say.
        messages.append({"role": "user", "content": "Please go on: write down what the documents say."})

    #   Good practice: build a subagent's hand-over in code from its recorded tool calls, so a timeout or a partial result can't fall out of the model's own summary.

    #   Bad practice: passing on only the subagent's final text: the model may leave out the timeout or call a failed search "nothing found", and the gap is hidden.

    # Step 3:

    # hand_over() builds the HandOver in code from the recorded searches, the text, the stop_reason and wrong_call.
    done = hand_over(section, done.searches, text, response.stop_reason, wrong_call)

    # report(section, done, log) prints what the coordinator will read: isError, the error_type, the documents and the years missed.
    report(section, done, log)

    # We return done; the coordinator reads done.as_result(): the last error no later search solved, or isError false and the documents.
    return done


def hand_over(section: str, searches: list[Search], text: str, stop_reason: str, wrong_call: str) -> HandOver:
    """Findings count only when documents are behind them, and documents only when somebody wrote down what they say."""
    if not searches:  # whatever it says now comes from its memory
        nothing = Search(section, "no source", [])
        nothing.error = structured_error("invalid_input", f"The subagent ended without a search. {wrong_call}".strip(), nothing,
                                         retryable=True, suggestions=["Start it again with a clearer task"], asked=section)
        return HandOver(searches=[nothing])
    if text:
        return HandOver(text if any(s.documents for s in searches) else "", searches)
    limits = {"max_tokens": "token limit", "model_context_window_exceeded": "token limit", "tool_use": "round limit"}
    kind = "resource_exhausted" if stop_reason in limits else "service_unavailable"
    return HandOver(searches=[cut_off(s, kind, limits.get(stop_reason, stop_reason)) for s in searches])


def cut_off(search: Search, kind: str, why: str) -> Search:
    """The subagent stopped before it wrote anything down, so its search counts as not answered."""
    lost, first = replace(search, reached=[], documents=[], error=None), search.error
    what = f"the subagent stopped before it wrote anything down: {why}"
    again = first is None or first["is_retryable"]  # a source that refused will still refuse
    if first:  # it had failed already: keep that reason, and add this one
        kind, what = first["error_type"], f"{first['failure_description']}; {what}"
    fewer = [f"Search again, for fewer years than {spans(search.years)}"] if again and search.years[1:] else []
    lost.error = structured_error(kind, what, lost, retryable=again, suggestions=fewer)
    return lost


def report(section: str, done: HandOver, log) -> None:
    error, count = done.error, sum(len(s.documents) for s in done.searches)
    if error:
        log(f"[3] {section}: isError true, {error['error_type']}, retryable {str(error['is_retryable']).lower()}")
        log(f"[3]   {count} documents, misses {spans(error['years_not_reached']) or 'all'}, impact {error['estimated_impact']}")
    else:
        log(f"[3] {section}: isError false, {count} documents")
