"""
The synthesis subagent: combines findings, and has no tools.

  - Without tools it can only use the findings in its prompt.
  - How its drafts are checked is in synthesis/ and findings/.
"""

from __future__ import annotations

AGENT = {
    "description": "Combines findings into one answer. Has no tools: it works only from the findings in its "
                   "prompt.",
    "tools": [],
    "prompt": "You combine research findings into a short answer. Use only the findings in the message and keep "
              "the source and date of each one.",
}
