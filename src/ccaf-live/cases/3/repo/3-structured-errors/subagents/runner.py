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


def run_subagent(client, section: str, task: str, log=quiet) -> HandOver:
    """One subagent, in a conversation of its own. `task` is all it knows."""
    messages, done, text, wrong_call = [{"role": "user", "content": task}], HandOver(), "", ""
    request = {"model": MODEL, "max_tokens": 16000, "system": system_prompt("document-analysis"), "tools": [SEARCH_TOOL]}
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(**request, messages=messages)
        if response.content:
            messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "tool_use":
            results = []
            for block in (b for b in response.content if b.type == "tool_use"):
                search, result = call_tool(section, block.name, block.input, log)
                if search:
                    done.searches.append(search)
                else:
                    wrong_call = result["failure_description"]
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(result), "is_error": result["isError"]})
            messages.append({"role": "user", "content": results})
            continue
        if response.stop_reason != "end_turn":  # cut off or refused: not a hand-over, whatever it says
            break
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if text:
            break
        messages.append({"role": "user", "content": "Please go on: write down what the documents say."})  # an empty reply

    # Step 3: Include partial results for partial failures: write the error into the hand-over, from the recorded searches.
    #
    #   If Claude wrote the hand-over alone, it could forget the timeout or call a failed search "nothing found"; for guidance the coordinator must get the 2 documents that arrived and the error that says 2022-2024 are missing.
    #
    #   Good practice: build a subagent's hand-over in code from its recorded tool calls, so a timeout or a partial result can't fall out of Claude's own summary.
    #   Bad practice: passing on only the subagent's final text: Claude may leave out the timeout or call a failed search "nothing found", and the gap is hidden.
    #
    #   The fix builds the hand-over in code from done.searches, findings and error together, whatever Claude's text says: hand_over(section, searches, text, stop_reason, wrong_call).
    # hand_over() counts findings only with documents behind them, and makes a subagent that never searched, or was cut off, an error too.
    done = hand_over(section, done.searches, text, response.stop_reason, wrong_call)
    # report(section, done, log) prints what the coordinator will read: isError, the error_type, the documents and the years missed.
    report(section, done, log)
    # The coordinator gets done.as_result(): the last error no later search solved, or isError false and the documents, with the findings.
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
