"""For refine/loop.py: a scripted Claude that plays the case study's two runs.

SENTENCE_ONLY: two versions from the sentence. Each one gets something right that the other gets wrong.
WITH_EXAMPLES: a version that passes the three examples, then the repaired one. The repaired one comes only when the
message really holds the failing case, so the script can't hide a loop that forgets to send it.
The versions are files in demo/versions/, so you can read them. They are written by hand, not by Claude."""

import json
from pathlib import Path

from claude_env import reply, text


def version(name: str) -> str:
    """The Python source of one version, without the comment for the reader at the top."""
    source = (Path(__file__).parent / "versions" / f"{name}.py").read_text(encoding="utf-8")
    return source.split("\n\n", 1)[1]


def as_reply(code: str):
    return reply("end_turn", text(json.dumps({"code": code})))


def repaired(**request):
    sent = request["messages"][-1]["content"]
    shown = all(part in sent for part in ("Input:", "31/13/2023", "Expected:", "Actual:", "2023-13-31"))
    return as_reply(version("examples_2" if shown else "examples_1"))


SENTENCE_ONLY = [as_reply(version("sentence_1")), as_reply(version("sentence_2"))]
WITH_EXAMPLES = [as_reply(version("examples_1")), repaired, repaired, repaired]
