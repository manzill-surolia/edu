"""
Topic 5.3 · RAG architecture — chunking, embedding, and the retrieval pipeline
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - The pipeline order: ingest -> chunk -> embed -> index -> (query) embed -> retrieve -> assemble prompt -> generate.
  - Chunk size trade-off: chunks that are too big dilute relevance and waste tokens, and chunks that are too small
    lose the surrounding context that gives a sentence its meaning.
  - Why chunks overlap. Overlap keeps a fact that sits on a boundary whole in at least one chunk.
  - Metadata travels with each chunk (doc_id, title, position) so the answer can cite its source and be filtered.
  - When RAG beats "put everything in the context window": large or changing corpora, cost, and citations.

KEY IDEAS
  - Chunk on natural boundaries (sentences, paragraphs, headings) where you can. Fixed character windows are a
    fallback.
  - The same embedding model must embed both the documents and the query. Vectors from different models are not
    comparable.
  - Distractor: "a 1M-token window makes RAG obsolete". Wrong. Sending the whole corpus on every call costs more,
    is slower, and suffers lost-in-the-middle (5.2). It also gives you no record of which source backed the answer.
  - Distractor: "bigger chunks are always safer". Wrong. They push the relevant sentence into the middle of a long
    block and crowd out other useful chunks.

RUN
  python chunk_and_embed.py          (offline, standard library only)
"""

from __future__ import annotations

import hashlib
import math
import re

from corpus import ALL_DOCS

# ---------------------------------------------------------------------------
# Step 1 · Chunking.
#
# Split on sentence boundaries first, then pack sentences into chunks of at most
# MAX_WORDS words. Carry the last OVERLAP sentence(s) of a chunk into the next one.
# That overlap is what keeps a fact split across two sentences retrievable from at
# least one chunk.
#
# The numbers here are tiny so the demo prints something readable. Real systems
# usually start around 200-800 tokens per chunk with 10-20% overlap, then tune by
# measuring retrieval quality, not by guessing.
# ---------------------------------------------------------------------------
MAX_WORDS = 30
OVERLAP = 1  # sentences carried into the next chunk

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def chunk_document(doc: dict, max_words: int = MAX_WORDS, overlap: int = OVERLAP) -> list[dict]:
    sentences = [s for s in SENTENCE_END.split(doc["text"]) if s.strip()]
    chunks: list[dict] = []
    current: list[str] = []
    for sentence in sentences:
        words_so_far = sum(len(s.split()) for s in current)
        if current and words_so_far + len(sentence.split()) > max_words:
            chunks.append(current)
            current = current[-overlap:] if overlap else []
        current.append(sentence)
    if current:
        chunks.append(current)

    # -----------------------------------------------------------------------
    # Every chunk keeps its metadata: the parent doc_id, the title and its
    # position. The chunk_id ("policy-returns#1") is what a citation points to.
    # Losing this metadata at ingest time is the most common reason a RAG answer
    # cannot cite anything.
    # -----------------------------------------------------------------------
    return [
        {
            "chunk_id": f"{doc['doc_id']}#{i}",
            "doc_id": doc["doc_id"],
            "title": doc["title"],
            "text": " ".join(sents),
        }
        for i, sents in enumerate(chunks)
    ]


# ---------------------------------------------------------------------------
# Step 2 · Embedding.
#
# A real pipeline calls an embedding model (for example Voyage AI) and gets back
# a dense vector that captures meaning. To stay offline and deterministic, this
# demo uses a "hashing trick" toy: each word (and word pair) is hashed into one of
# DIM buckets, and the vector is L2-normalised.
#
# What the toy keeps: texts that share words score high on cosine similarity.
# What it loses: true synonyms ("refund" vs "money back"). That gap is exactly why
# 5.4 combines vector search with BM25 rather than trusting either one alone.
# ---------------------------------------------------------------------------
DIM = 256
TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "be", "we", "with", "by", "it", "if", "can", "must", "our", "will", "has", "have", "i", "do", "how", "what", "when", "my"}


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if t not in STOPWORDS]


def embed(text: str) -> list[float]:
    vec = [0.0] * DIM
    words = tokenize(text)
    features = words + [a + "_" + b for a, b in zip(words, words[1:])]
    for feature in features:
        h = int(hashlib.md5(feature.encode()).hexdigest(), 16)
        vec[h % DIM] += 1.0 if (h >> 8) % 2 else -1.0  # signed hashing reduces collisions' bias
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))  # both are unit vectors, so the dot product is the cosine


# ---------------------------------------------------------------------------
# Step 3 · Index and retrieve.
#
# The "index" here is a list of (chunk, vector) pairs and retrieval is a linear
# scan. A vector database (pgvector, OpenSearch, a managed service) does the same
# job with approximate-nearest-neighbour search, so it scales to millions of
# chunks. The interface stays the same: query vector in, top-k chunks out.
# ---------------------------------------------------------------------------
def build_index(docs: list[dict]) -> list[tuple[dict, list[float]]]:
    index = []
    for doc in docs:
        for chunk in chunk_document(doc):
            index.append((chunk, embed(chunk["title"] + ". " + chunk["text"])))
    return index


def retrieve(index, query: str, k: int = 3) -> list[tuple[float, dict]]:
    q = embed(query)  # same embedding function as the documents (rule from the header)
    scored = sorted(((cosine(q, vec), chunk) for chunk, vec in index), key=lambda p: p[0], reverse=True)
    return scored[:k]


# ---------------------------------------------------------------------------
# Step 4 · Assemble the prompt.
#
# Only the top-k chunks go to Claude, each wrapped in a tag that carries its id.
# The documents come first and the question last (see 5.2). The instruction asks
# Claude to cite chunk ids and to say so when the context does not hold the answer,
# which stops it from filling gaps with guesses.
# ---------------------------------------------------------------------------
def build_prompt(query: str, hits: list[tuple[float, dict]]) -> str:
    docs = "\n".join(
        f'<chunk chunk_id="{c["chunk_id"]}" title="{c["title"]}">\n{c["text"]}\n</chunk>' for _, c in hits
    )
    return (
        f"<context>\n{docs}\n</context>\n\n"
        "Answer using only the context above. Cite the chunk_id for each claim in [brackets]. "
        "If the context does not contain the answer, say so.\n\n"
        f"Question: {query}"
    )


if __name__ == "__main__":
    first = chunk_document(ALL_DOCS[0])
    print(f"'{ALL_DOCS[0]['title']}' -> {len(first)} chunks (max {MAX_WORDS} words, overlap {OVERLAP} sentence):")
    for c in first:
        print(f"  {c['chunk_id']:<20} {c['text'][:90]}...")

    index = build_index(ALL_DOCS)
    print(f"\nIndexed {len(index)} chunks from {len(ALL_DOCS)} documents ({DIM}-dim toy vectors).")

    # Try "How many days do I have to send back a phone?" as well. The toy
    # embedding has no idea that "send back" means "return", so it drifts to the
    # shipping chunks. A real embedding model closes much of that gap, and 5.4
    # (hybrid search) is the standard safety net.
    query = "What is the return window for phones and laptops?"
    hits = retrieve(index, query)
    print(f"\nQuery: {query}")
    for score, chunk in hits:
        print(f"  {score:.3f}  {chunk['chunk_id']}")

    print("\nPrompt sent to Claude:\n" + "-" * 60)
    print(build_prompt(query, hits))
