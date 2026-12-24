"""For agent/explore.py and the tests: a stand-in for Claude, so the project runs without a key.

It is not Claude, and what it picks says nothing about how often Claude picks right. It is three small rules, written to
repeat the case study's mistake. They read the descriptions that the code really sent, so if you make one vague again,
the pick goes wrong again. Run with --live to see what Claude does."""

import json
import re

from claude_env import reply, text, tool_use

FALLBACK = "grep_files"  # the case study's mistake: with nothing to go by, search for the text


def scripted_claude(**request):
    """One reply. It gets the same arguments as client.messages.create()."""
    last = request["messages"][-1]["content"]
    if not isinstance(last, str):  # the tool's result is back: report what is in it, right or wrong
        places = json.loads(last[0]["content"][0]["text"]).get("matches", [])
        return reply("end_turn", text(f"I found {len(places)} places in {len({p['file'] for p in places})} files."))

    # 1. What is the question about? Who uses a name, where it is defined, or a piece of text.
    kind = "USED" if re.search(r"\buse[ds]?\b", last) else "DEFINED" if "defined" in last else "TEXT"
    # 2. Which tool says that it is for this kind of question?
    says = {tool["name"]: tool["description"] for tool in request["tools"]}
    fits = [name for name, words in says.items() if re.match(rf"Use it to find .*\b{kind}\b", words)]
    # 3. None of them says so: search for the text.
    pick = fits[0] if fits else FALLBACK

    field = next(tool for tool in request["tools"] if tool["name"] == pick)["input_schema"]["required"][0]
    quoted = re.search(r"'([^']+)'", last)
    name = re.search(r"(\w+) module\b|\b([A-Z]\w*[A-Z]\w*|\w+_\w+)\b", last)  # passwords module, UserService, move_event
    return reply("tool_use", tool_use("t1", pick, {field: quoted[1] if quoted else name[1] or name[2]}))
