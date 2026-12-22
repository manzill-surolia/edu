"""
Topic 5.4 · Semantic search, BM25, and hybrid retrieval
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - BM25 = lexical scoring: term frequency (with saturation k1), inverse document frequency, and document-length
    normalisation (b). It is strong on exact terms such as error codes, SKUs and names.
  - Semantic (vector) search = meaning: it finds paraphrases and synonyms but can miss rare exact tokens.
  - Hybrid retrieval runs both and fuses the ranked lists. Reciprocal Rank Fusion (RRF) needs no score
    calibration because it uses only ranks.
  - Re-ranking: a second, more expensive stage (cross-encoder or an LLM) re-orders the fused top-N.

KEY IDEAS
  - BM25 scores and cosine scores sit on different scales, so adding them raw is a classic mistake. Use RRF, or
    normalise the scores first.
  - RRF score = sum over lists of 1 / (k + rank), with k around 60. A document ranked well in either list rises.
  - Distractor: "vector search replaces keyword search". Wrong. Queries for part numbers, function names or
    quoted phrases often fail on embeddings alone.
  - Distractor: "pick the higher raw score". Wrong. The two scores are not comparable, as noted above.

RUN
  python hybrid_search.py                              (offline demo, two queries)
  python hybrid_search.py "refund for a damaged parcel"
"""

from __future__ import annotations

import math
import sys
from collections import Counter

from chunk_and_embed import build_index, cosine, embed, tokenize
from corpus import ALL_DOCS


# ---------------------------------------------------------------------------
# BM25, written out in full so every term of the formula is visible.
#
#   score(q, d) = sum over query terms t of
#       IDF(t) * tf(t, d) * (k1 + 1) / (tf(t, d) + k1 * (1 - b + b * |d| / avgdl))
#
# - IDF(t): rare terms count more ("lithium" beats "shipping").
# - k1 (about 1.2-2.0): term-frequency saturation, so the 10th repeat adds little.
# - b (about 0.75): length normalisation, so long documents don't win just by
#   containing more words.
# ---------------------------------------------------------------------------
class BM25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [tokenize(t) for t in texts]
        self.lengths = [len(d) for d in self.docs]
        self.avgdl = sum(self.lengths) / max(len(self.docs), 1)
        self.tf = [Counter(d) for d in self.docs]
        df = Counter(term for d in self.docs for term in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def score(self, query: str, i: int) -> float:
        s = 0.0
        for term in tokenize(query):
            if term not in self.tf[i]:
                continue
            tf = self.tf[i][term]
            denom = tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avgdl)
            s += self.idf[term] * tf * (self.k1 + 1) / denom
        return s

    def search(self, query: str, k: int) -> list[int]:
        scores = [(self.score(query, i), i) for i in range(len(self.docs))]
        return [i for s, i in sorted(scores, reverse=True)[:k] if s > 0]


# ---------------------------------------------------------------------------
# Reciprocal Rank Fusion.
#
# Each retriever returns an ordered list of chunk positions. RRF ignores the raw
# scores and adds 1 / (k + rank) for every list a chunk appears in. A chunk that is
# 1st in BM25 and absent from vector search still scores well; a chunk that is 3rd
# in both scores better than either alone. k = 60 is the value from the original
# paper and a safe default.
# ---------------------------------------------------------------------------
def rrf(rankings: list[list[int]], k: int = 60) -> list[tuple[float, int]]:
    fused: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            fused[item] = fused.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(((s, i) for i, s in fused.items()), reverse=True)


# ---------------------------------------------------------------------------
# The hybrid retriever: both searches run over the same chunk list, so their
# result positions refer to the same chunks and can be fused directly.
# In production the two lists usually come from different systems (e.g. an
# OpenSearch BM25 index and a vector store), joined on chunk_id.
# ---------------------------------------------------------------------------
class HybridRetriever:
    def __init__(self, docs: list[dict]):
        self.index = build_index(docs)  # (chunk, vector) pairs from 5.3
        self.chunks = [c for c, _ in self.index]
        self.bm25 = BM25([c["title"] + " " + c["text"] for c in self.chunks])

    def vector_search(self, query: str, k: int) -> list[int]:
        q = embed(query)
        scored = sorted(((cosine(q, v), i) for i, (_, v) in enumerate(self.index)), reverse=True)
        return [i for _, i in scored[:k]]

    def search(self, query: str, k: int = 3, pool: int = 8) -> dict:
        lexical = self.bm25.search(query, pool)
        semantic = self.vector_search(query, pool)
        fused = rrf([lexical, semantic])[:k]
        # A re-ranking stage would go here: send the fused top-N to a
        # cross-encoder or to Claude with "rank these passages for the query",
        # then keep the best k. It is the expensive step, so it only sees a few.
        return {
            "bm25": [self.chunks[i]["chunk_id"] for i in lexical[:k]],
            "vector": [self.chunks[i]["chunk_id"] for i in semantic[:k]],
            "hybrid": [(round(s, 4), self.chunks[i]["chunk_id"]) for s, i in fused],
        }


if __name__ == "__main__":
    retriever = HybridRetriever(ALL_DOCS)
    queries = sys.argv[1:] or [
        "lithium batteries air",             # exact rare term: BM25 shines
        "my parcel showed up broken",        # paraphrase of "damaged": neither is perfect alone
    ]
    for q in queries:
        result = retriever.search(q)
        print(f"\nQuery: {q}")
        print(f"  BM25   : {result['bm25']}")
        print(f"  Vector : {result['vector']}")
        print(f"  Hybrid : {result['hybrid']}")
