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

# Step 6: Remove keyword-sensitive instructions: they create unintended tool associations.
#
#   Claude reads the system prompt together with the tool descriptions, and an order in the prompt weighs a lot. "Always analyze the document first" sounds harmless, but "analyze" is also the first word of analyze_document, so it reads as "call analyze_document first", whatever that tool's NOT FOR says. In the scripted run, three of the six questions then go to analyze_document.
#
#   Good practice: Word system-prompt instructions so no verb echoes a tool's name unless you mean that tool, because Claude reads the prompt and the tool descriptions together.
#   Bad practice: Adding a harmless-sounding order such as PULLING, "Always analyze the document first": in the run three of six questions go to analyze_document.
#
#   So the wish stays and the keyword goes: REPAIRED says "Read every result to its end" instead, and document_desk.py runs the same questions with each sentence added by prompt_with(line).
# PULLING is the one sentence that spoiled the choice; SYSTEM itself leaves the choice of a tool to the descriptions.
PULLING = "Always analyze the document first, so that nothing is missed."

# The same wish without the name of a tool in it.
REPAIRED = "Read every result to its end, so that nothing is missed."
