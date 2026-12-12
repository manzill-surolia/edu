"""4A.06 · Document Structure Patterns for Multi-Part Tasks

Problem: Questions over several documents (a returns policy, a shipping FAQ and a
customer's email) invite answers that blend sources or credit a fact to the wrong
document, and the shipping fee appears in two of them. Some tasks are independent,
while others need an earlier result, and running a dependent task as one request
hides the decision that the next step relies on.

Solution: Put each document in a numbered <document> block with <source> and
<document_content>, placed before the questions. Independent questions are answered
in one request, each citing a document index and a verbatim quote, and code checks
every quote against its cited document to catch misattribution. A dependent task runs
as separate turns in one conversation, because its second step needs the first
step's result.

Flow:
  Checker:    test known quotes -> ok, misattributed or unsupported
  Parallel:   documents first, questions last -> one structured request -> check each quote
  Sequential: decide the refund -> keep the full reply -> draft the customer reply

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the structured answers; re normalises spacing in the
# quote check.
import json
import re

# The Anthropic SDK: the client, plus the Message type for the return annotations.
import anthropic
from anthropic.types import Message

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Three documents, each a (source, content) pair: a policy, an FAQ and an email.
DOCS = [  # (source, content). The shipping fee appears in two of them on purpose.
    ("returns-policy.md", "Unused items can be returned within 30 days of delivery. "
     "Items damaged in delivery are refunded in full, including the shipping fee. "
     "Refunds reach the original payment method within 5 business days."),  # the rule
    ("shipping-faq.md", "Orders placed before 14:00 CET ship the same day. Delivery "
     "takes 2-3 business days in Germany. All parcels are sent with DHL, and the "
     "shipping fee is 4.90 EUR."),  # the fee's amount, not whether it is refunded
    ("email from Dana, 2026-09-26", "Order A-1001 was due on 18 September but "
     "arrived on 25 September, and the lamp base is cracked. I'd like my money back, "
     "including the 4.90 EUR shipping fee."),  # the customer's claim, not the policy
]

# Four independent questions: none needs another's answer, so one request can do all.
QUESTIONS = [
    "How long does a refund take to reach the customer?",  # returns policy
    "Which carrier delivers the parcels?",  # shipping FAQ
    "How many days late did order A-1001 arrive?",  # the customer's email
    "Is the shipping fee refunded for an item damaged in delivery?",  # fee in 2 documents
]

# One answer: the question number, the answer, the document it cites and a quote.
ANSWER = {
    "type": "object",  # the citation fields make every answer checkable
    "properties": {"question": {"type": "integer"}, "answer": {"type": "string"},
                   "document_index": {"type": "integer"}, "quote": {"type": "string"}},
    "required": ["question", "answer", "document_index", "quote"],  # all four, always
    "additionalProperties": False,
}
# The whole reply: a list of those answers.
SCHEMA = {"type": "object",
          "properties": {"answers": {"type": "array", "items": ANSWER}},
          "required": ["answers"], "additionalProperties": False}


# Wraps every document in a numbered <document> block inside one <documents> block.
def documents_xml() -> str:
    # NUMBERED BLOCKS: an index per document makes every claim attributable.
    blocks = [f'<document index="{i}">\n<source>{source}</source>\n'
              f"<document_content>\n{content}\n</document_content>\n</document>"
              for i, (source, content) in enumerate(DOCS, 1)]  # indexes start at 1
    return "<documents>\n" + "\n".join(blocks) + "\n</documents>"


# Checks one citation: is the quote really in the document it names?
def attribution(index: int, quote: str) -> str:
    """MISATTRIBUTION TEST: the quote must appear in the document it cites."""
    def norm(text: str) -> str:  # ignore case and spacing; the words must match
        return re.sub(r"\s+", " ", text).strip().lower()

    # Every document that contains the quote (an empty quote matches none).
    found = [i for i, (_, content) in enumerate(DOCS, 1)
             if norm(quote) and norm(quote) in norm(content)]
    if index in found:
        return "ok"  # in the cited document
    if found:
        return f"MISATTRIBUTED (the quote is in document {found[0]})"  # wrong document
    return "UNSUPPORTED (the quote is in no document)"


# One model call, optionally with a JSON schema; stops on a refusal or cut-off.
def ask(messages: list, schema: dict | None = None) -> Message:
    options = {}  # no output format unless a schema is given
    if schema:  # the reply must then parse and match the schema
        options["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    response = client.messages.create(model=MODEL, max_tokens=16000,
                                      messages=messages, **options)
    # A refusal or cut-off reply can't be parsed or built on, so stop here.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return response


# The text of a reply, without its thinking blocks.
def text_of(response: Message) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


# Test the checker, answer the questions in one request, then run the two-step task.
if __name__ == "__main__":
    # Step 1: test the checker on three known cases before trusting it.
    print("checker on known cases:")
    for index, quote in ((1, "within 5 business days"), (1, "sent with DHL"),
                         (2, "refunds are instant")):
        # Step 2: expected ok, misattributed, unsupported.
        print(f"  document {index}, {quote!r}: {attribution(index, quote)}")

    # Step 3: PARALLEL: the questions do not depend on each other, so one request
    # answers them all. LONG-CONTEXT ORDERING: documents first, questions last.
    questions = "\n".join(f"{n}. {q}" for n, q in enumerate(QUESTIONS, 1))
    prompt = (f"{documents_xml()}\n\nAnswer each question below from the documents "
              "above. For each answer give the index of the document it comes from "
              "and a short quote copied word for word from that document, because "  # why
              f"we check every quote against its source.\n\n<questions>\n{questions}"
              "\n</questions>")  # the questions come last
    response = ask([{"role": "user", "content": prompt}], SCHEMA)  # Step 4: one request
    print("\nparallel answers:")
    for a in json.loads(text_of(response))["answers"]:
        check = attribution(a["document_index"], a["quote"])  # Step 5: check each quote
        print(f"  Q{a['question']} doc {a['document_index']} {check}: {a['answer']}")

    # SEQUENTIAL: step 2 needs step 1's decision, so they are separate turns in one
    # conversation. The decision can be checked or logged before step 2 runs.
    # Step 6: first turn: decide the refund from the returns policy.
    messages = [{"role": "user", "content": f"{documents_xml()}\n\nFrom the returns "
                 "policy, decide whether the customer in document 3 gets a refund "
                 "and for what. Answer in two sentences."}]
    response = ask(messages)  # the decision, as free text
    print(f"\nstep 1: {text_of(response)}")
    # Step 7: keep the full reply, so the next turn builds on the decision.
    messages.append({"role": "assistant", "content": response.content})  # full
    # Step 8: second turn: draft the customer reply from that decision.
    messages.append({"role": "user", "content": "Using that decision, draft the "
                     "reply to the customer in plain text, under 100 words."})
    print(f"step 2: {text_of(ask(messages))}")
