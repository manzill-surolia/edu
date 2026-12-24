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

# Step 6: Don't put a word that starts a tool's name into the prompt.
#   Why: the prompt then pulls every document question to analyze_document.
#   - "Analyze" is also the first word of that tool's name.
#   - This holds whatever its description says it is not for.
PULLING = "Always analyze the document first, so that nothing is missed."

# The same wish without the name of a tool in it.
REPAIRED = "Read every result to its end, so that nothing is missed."
