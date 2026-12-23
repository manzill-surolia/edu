"""
D2.1 · The desk's system prompt, and one sentence that spoiled the choice of tools

SYSTEM says what the desk is for and leaves the choice of a tool to the descriptions. The other two texts are one more
sentence for it: the one that pulled Claude to the wrong tool, and the one that replaced it.
"""

from __future__ import annotations

SYSTEM = """You help the claims team of Larkway Travel Insurance with questions about policies, claims and documents.

Pick the tool whose description fits the question. If none of them fits, say so. Take every figure from a tool's result, and \
say which document it comes from."""

# Step 6: One careful-sounding sentence. "Analyze" is also the first word of analyze_document, so the prompt
# now pulls every question about a document to that tool, whatever its description says it is not for.
PULLING = "Always analyze the document first, so that nothing is missed."

# The same wish without the name of a tool in it.
REPAIRED = "Read every result to its end, so that nothing is missed."
