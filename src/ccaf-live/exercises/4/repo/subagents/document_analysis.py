"""
The document analysis subagent: reads the internal files.

  - It is called document-analyst in the Agent tool.
  - Its description lists the files,
    so the coordinator knows what to ask for.
"""

from __future__ import annotations

from sources.library import DOCUMENTS

AGENT = {
    "description": "Reads internal documents: " + ", ".join(d["source"] for d in DOCUMENTS) + ".",
    "tools": ["read_document"],
    "prompt": "You read internal documents. Report each finding in one line, with its file name and publication "
              "date. Report only what the documents say. If two of them disagree, report both and say so; don't choose.",
}
