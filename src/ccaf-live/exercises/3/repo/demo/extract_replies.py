"""For extraction/extract.py: a scripted Claude that reads all three papers correctly, gaps included."""

from claude_env import reply, tool_use
from papers.library import PAPERS

SCRIPT = [reply("tool_use", tool_use(f"t{i}", "record_study", p["gold"])) for i, p in enumerate(PAPERS, 1)]
