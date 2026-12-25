"""
The desk's system prompt, and one sentence that spoiled the tool choice.

SYSTEM says what the desk is for.
  - It leaves the choice of a tool to the descriptions.
The other two texts are one more sentence for it:
  - the one that pulled Claude to the wrong tool;
  - the one that replaced it.
"""

from __future__ import annotations

SYSTEM = """You help the claims team of Larkway Travel Insurance with questions about policies, claims and documents.

Pick the tool whose description fits the question. If none of them fits, say so. Take every figure from a tool's result, and \
say which document it comes from."""

# Step 6:

# PULLING is the extra sentence of the system prompt that pulls the model to the wrong tool: its verb "analyze" echoes the name analyze_document.
PULLING = "Always analyze the document first, so that nothing is missed."

# REPAIRED says the same wish without the name of a tool in it.
REPAIRED = "Read every result to its end, so that nothing is missed."
