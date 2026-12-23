"""The web-search subagent: published evidence, one subtopic at a time. Its tool retries and reports a timeout."""

from __future__ import annotations

from subagents.runner import Subagent
from tools.scoped import TOOLS_FOR

WEB_SEARCH = Subagent(
    name="web-search",
    description="Finds published evidence on the web. Give it one subtopic and what to report.",
    prompt="You research one subtopic with search_web. Report only what the pages say. For every number give the url, "
           "the publication date and how it was measured. If you find nothing, say so.",
    tools=TOOLS_FOR["web-search"])
