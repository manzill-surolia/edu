"""5D.06 · Claim-to-Source Mappings — Why Every Sentence Needs a Source

Problem: An answer about an e-bike return mixes sentences taken from the returns
policy and the support handbook with sentences the model may have filled in
itself. A reader can't tell which is which, or check a claim against the exact
passage it came from.

Solution: With citations enabled on the source documents, the API splits the
answer into text blocks, and each cited block carries pointers to the exact
passage: document index, character range and cited text. The sample renders the
answer with inline [n] markers and a source list. It checks every cited_text
against the source slice it points to, and flags any sentence-sized claim with no
citation as unsupported.

Flow:
  Ask:        attach sources, citations on -> ask the question -> answer in text blocks
  Each block: append its text -> check each citation's range -> add [n] and a source line ↺
  Uncited:    split into sentences -> 6+ words flagged as no source

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: re splits uncited text into sentences.
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The source documents as (title, text). A citation points into one of these texts
# by its index in this list and a character range.
SOURCES = [
    ("Returns policy v4 (2026-07)",  # document 0
     "Accessories can be returned within 45 days with a receipt. E-bikes can be "
     "returned within 14 days if ridden less than 50 km. Returned e-bikes are "  # 50 km
     "inspected before a refund is issued. Refunds go back to the original payment "
     "method within 10 working days."),
    ("Support handbook, section 7",  # document 1
     "If an e-bike has been ridden more than 50 km, offer a repair or store credit "
     "instead of a refund. Agents may approve store credit up to EUR 500 without a "
     "manager."),  # an agent's approval limit
]


# Wraps each source as a document block with citations turned on.
def documents() -> list[dict]:
    return [{"type": "document", "title": title, "citations": {"enabled": True},
             "source": {"type": "text", "media_type": "text/plain", "data": text}}
            for title, text in SOURCES]  # same order as SOURCES, so indexes match


# Sends the documents and the question. The answer comes back as text blocks, and
# the cited ones carry their citations.
def ask(question: str):
    # Citations can't be combined with output_config.format: plain text it is.
    response = client.messages.create(
        model=MODEL, max_tokens=4000, output_config={"effort": "low"},
        messages=[{"role": "user", "content": documents() + [  # Step 1: the sources
            {"type": "text", "text": question}]}])  # Step 2: then the question
    # Step 3: a complete answer, or stop here.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return response


# Builds the answer with [n] markers and a source list, and collects every problem
# found on the way.
def render(response) -> tuple[str, list[str], list[str]]:
    answer, refs, problems = "", [], []  # the text, the source list, the warnings
    for block in response.content:  # block by block ↺
        if block.type != "text":  # only text blocks carry the answer
            continue
        answer += block.text  # Step 4: append the block's text
        for c in block.citations or []:
            source = SOURCES[c.document_index][1]  # the document this citation points at
            # Step 5 - VERIFY THE POINTER: the cited text is what sits at that range.
            if source[c.start_char_index:c.end_char_index].strip() != \
                    c.cited_text.strip():
                problems.append(f"citation does not match its range: {c.cited_text!r}")
            # Step 6: a numbered source line, and its [n] marker after the block's text.
            refs.append(f"[{len(refs) + 1}] {c.document_title}, chars "
                        f"{c.start_char_index}-{c.end_char_index}: {c.cited_text!r}")
            answer += f" [{len(refs)}]"
        if not block.citations:  # UNSUPPORTED: claim-sized text with no source
            # Step 7: split the uncited text into sentences.
            for sentence in re.split(r"(?<=[.!?])\s+", block.text.strip()):
                if len(sentence.split()) >= 6:  # Step 8: 6+ words is a claim: flag it
                    problems.append(f"no source: {sentence!r}")
    return answer, refs, problems


# Ask one question that needs both sources, then show the answer, sources and checks.
if __name__ == "__main__":
    question = ("A customer rode their e-bike 80 km and wants to return it after 10 "
                "days. What can we offer, and can an agent approve it alone?")
    answer, refs, problems = render(ask(question))  # Steps 1-8
    print(answer, "\n")  # the answer with its [n] markers
    print("\n".join(refs))  # the numbered source list
    print("\nChecks:")
    print("\n".join(f"  {p}" for p in problems)
          or "  every claim has a verified source")
