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

#   Good practice: Word system-prompt instructions so no verb echoes a tool's name unless you mean that tool, because Claude reads the prompt and the tool descriptions together.

#   Bad practice: Adding a harmless-sounding order such as PULLING, "Always analyze the document first": in the run three of six questions go to analyze_document.

# Step 6:

PULLING = "Always analyze the document first, so that nothing is missed."

# The same wish without the name of a tool in it.
REPAIRED = "Read every result to its end, so that nothing is missed."
