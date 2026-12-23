"""For validation/retry.py: one draft with format mistakes, and one paper that never states its sample size."""

from claude_env import reply, tool_use
from papers.library import PAPERS

DESK, LIGHT, NAP = (p["gold"] for p in PAPERS)

# A draft with two format mistakes. A live run starts from it as well, so that there is something to repair.
DRAFT = {**DESK, "published": "March 2024", "doi": "https://doi.org/10.5555/demo.desk"}
SCRIPT = [reply("tool_use", tool_use("t1", "record_study", DESK)),   # retry: both formats right
          reply("tool_use", tool_use("t2", "record_study", LIGHT)),  # sample size is null...
          reply("tool_use", tool_use("t3", "record_study", LIGHT)),  # ...and null again on retry
          reply("tool_use", tool_use("t4", "record_study", NAP))]    # valid first time
