"""
The document desk's six tools as Claude reads them: a contract each.

  PURPOSE    what the tool does, in one sentence
  INPUT      every field, with a value that shows its form
  RETURNS    every field that comes back
  USE WHEN   the questions it is for
  NOT FOR    the questions of another tool, with that tool's name
  EXAMPLE    a question, and the input that answers it

Claude never sees the code behind a tool.
  - It sees only the name, the description and the input_schema.
  - The Claude API has no field for what a call returns,
    so the description says that too.
descriptions/check.py runs every example,
so the text and the code can't drift apart unseen.
"""

from __future__ import annotations


def schema(**fields: dict) -> dict:
    """An input schema in which every field is required and no other field is allowed."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


DOCUMENT_ID = {"type": "string", "pattern": r"^(DOC|LT)-\d+$", "description": "A document number such as DOC-31, or a policy number such as LT-204"}

TOOLS = [
    # Step 2: Write tool descriptions that clearly differentiate each tool's purpose, with input formats and example queries.
    #
    #   Three of these tools read the same policy, so a vague text can't tell them apart: extract_coverage_terms gives the figures (a limit, a deductible), analyze_document says only what a text is about, and verify_claim_against_policy checks one claim. The old analyze_content promised "findings" on any content, which sounds like it answers everything. Now each is one of three purpose-specific tools, and its text must say which questions are its own and which belong to similar alternatives.
    #
    #   Good practice: Give each tool's description its purpose, its inputs with examples, what it returns, when to use it, and when not, naming the tool to use instead.
    #   Bad practice: A description that promises results on anything, like the old "returns findings": it seems to fit every question, so Claude picks it for the wrong ones.
    #
    #   So every description is a contract in six parts, defined input/output contracts: PURPOSE, INPUT with its input formats, RETURNS with every field, USE WHEN, NOT FOR with boundary explanations that name the rival tool, and EXAMPLE, a question with its input; schema(**fields) makes every INPUT field required.
    # extract_coverage_terms is for the figures of a policy; its NOT FOR sends one claim to verify_claim_against_policy and an overview to analyze_document.
    {"name": "extract_coverage_terms",
     "description": """PURPOSE: Reads from a policy what it pays for one kind of cover.
INPUT: policy_id, such as LT-204. cover: medical, baggage, cancellation or delay.
RETURNS: policy_id, cover, limit (dollars per trip), deductible (dollars), not_covered, source_quote (the policy's own sentence).
USE WHEN: the question is about a policy: its limit, its deductible, or what it leaves out.
NOT FOR: one claim, as in "Is TC-118 covered?": use verify_claim_against_policy. What a text is about: use analyze_document.
EXAMPLE: "How much does LT-207 pay if I have to cancel?" -> {"policy_id": "LT-207", "cover": "cancellation"}""",
     "input_schema": schema(policy_id={"type": "string", "pattern": r"^LT-\d+$", "description": "A policy number such as LT-204"},
                            cover={"type": "string", "enum": ["medical", "baggage", "cancellation", "delay"],
                                   "description": "The kind of cover"})},
    # analyze_document only summarises: its RETURNS says the summary has no limits or amounts, so a question about a figure goes elsewhere.
    {"name": "analyze_document",
     "description": """PURPOSE: Says in a few sentences what one of our documents is about.
INPUT: document_id, such as DOC-31, or a policy number such as LT-204.
RETURNS: document_id, title, summary (prose, without limits or amounts).
USE WHEN: someone wants a short overview of a document that they haven't read.
NOT FOR: a limit or a deductible: use extract_coverage_terms. The exact words: use retrieve_internal_document.
EXAMPLE: "What is DOC-35 about?" -> {"document_id": "DOC-35"}""",
     "input_schema": schema(document_id=DOCUMENT_ID)},
    # verify_claim_against_policy takes only a claim_id that matches ^TC-\d+$, so a policy number given to it is refused.
    {"name": "verify_claim_against_policy",
     "description": """PURPOSE: Checks one claim against the customer's policy and works out what can be paid. It pays nothing itself.
INPUT: claim_id, such as TC-118. The tool finds the policy by itself.
RETURNS: claim_id, policy_id, is_covered (true or false), reason, payable (dollars, after the deductible), source_quote.
USE WHEN: the question names a claim, and asks if it is covered or how much can be paid for it.
NOT FOR: a policy in general, as in "What does LT-204 pay for baggage?": use extract_coverage_terms.
EXAMPLE: "Can we accept TC-125?" -> {"claim_id": "TC-125"}""",
     "input_schema": schema(claim_id={"type": "string", "pattern": r"^TC-\d+$", "description": "A claim number such as TC-118"})},

    # Step 3: Eliminate functional overlap: rename the three look-ups after what they take, one input form each.
    #
    #   The old look-ups were fetch_url, load_document and search_documents: three words for "get", and each took any text. In Claude's eyes their jobs overlapped, so in the scripted run "Load https://status.ternair.example/TA214" went to load_document, and "the full text of document DOC-32 out of the database" went to search_documents.
    #
    #   Good practice: Name look-alike tools after the input each one takes, and check each input's form in code, so Claude can tell them apart and a wrong input is refused.
    #   Bad practice: Three tools named for "get" that take any text: to Claude their jobs look the same, and in the run a web address went to load_document.
    #
    #   Renaming tools after what they take fixes it, with descriptions updated to match: retrieve_external_url takes a url, retrieve_internal_document a document_id, query_document_index a query, and schema(**fields) gives each input one form.
    # retrieve_external_url: only an address that starts with https://, so a document number such as DOC-32 is refused.
    {"name": "retrieve_external_url",
     "description": """PURPOSE: Opens one public web page of another company, such as an airline's flight status.
INPUT: url, the full address, starting with https://. Take it from the question, never make one up.
RETURNS: url, title, text.
USE WHEN: the question gives a web address (https://...).
NOT FOR: our own documents, which have a number and no address: use retrieve_internal_document.
EXAMPLE: "Was it raining? https://weather.example/porto/2026-11-12" -> {"url": "https://weather.example/porto/2026-11-12"}""",
     "input_schema": schema(url={"type": "string", "pattern": r"^https://\S+$", "description": "The full address, starting with https://"})},
    # retrieve_internal_document: one of our own documents by its number (DOCUMENT_ID), and every word of it comes back.
    {"name": "retrieve_internal_document",
     "description": """PURPOSE: Opens one of our own documents and gives back every word of it.
INPUT: document_id, such as DOC-31, or a policy number such as LT-204.
RETURNS: document_id, title, text (the whole document).
USE WHEN: the question names a document and needs its full text or its exact words.
NOT FOR: a short overview: use analyze_document. A web address: use retrieve_external_url. No number given: use query_document_index.
EXAMPLE: "Read me the notice DOC-35." -> {"document_id": "DOC-35"}""",
     "input_schema": schema(document_id=DOCUMENT_ID)},
    # query_document_index: one to three words when nobody gave a number; total 0 means that no document holds them.
    {"name": "query_document_index",
     "description": """PURPOSE: Finds out which of our documents mention something.
INPUT: query, one to three words. A document is found when it holds all of them.
RETURNS: query, matches (for each one document_id, title and a sentence, not the whole text), total (0 means that none of them does).
USE WHEN: nobody gave a number, as in "Which documents mention ...?"
NOT FOR: a document whose number is known: use retrieve_internal_document.
EXAMPLE: "Did a clinic write to us?" -> {"query": "clinic"}""",
     "input_schema": schema(query={"type": "string", "description": "One to three words to look for"})},
]
