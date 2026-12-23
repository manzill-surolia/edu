"""For extraction/few_shot.py: the four test papers twice, first with planted mistakes, then all correct."""

from claude_env import reply, tool_use
from papers.library import FORMAT_TESTS

# The mistakes these formats invite: null for a number that sits in a table, counting everyone who enrolled, and
# copying the whole reference list.
MISTAKES = {
    "inline-table": {"sample_size": None},
    "bibliography-narrative": {"sample_size": 140,
                               "cited_works": [{"author": "Farrow", "year": 2009}, {"author": "Dlamini", "year": 2013}]},
    "bibliography-table": {"cited_works": [{"author": "Virtanen", "year": 2016}, {"author": "Reyes", "year": 2012}]}}


def replies(changes: dict[str, dict]) -> list:
    """The right record for each test paper, with these changes."""
    return [reply("tool_use", tool_use(f"t-{p['id']}", "record_study", {**p["gold"], **changes.get(p["id"], {})}))
            for p in FORMAT_TESTS]


SCRIPT = replies(MISTAKES) + replies({})
