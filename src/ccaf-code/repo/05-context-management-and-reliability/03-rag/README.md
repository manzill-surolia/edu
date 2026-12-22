# 03-rag · Retrieval-augmented generation (topics 5.3, 5.4, 5.5)

Three files, one pipeline. Each file runs offline with the Python standard library and works on the small built-in
corpus in `corpus.py`.

| Step | File | What it shows |
| --- | --- | --- |
| Ingest | `chunk_and_embed.py` (5.3) | Splits documents into overlapping chunks, embeds them as toy hashed vectors, and runs a cosine-similarity search. |
| Search | `hybrid_search.py` (5.4) | Runs BM25 (keyword) and vector (semantic) search, then fuses both lists with Reciprocal Rank Fusion (RRF). |
| Answer | `multi_index_citations.py` (5.5) | Routes a query to several indexes, filters by score, guards against prompt injection, and builds a prompt with citations. |

```bash
python chunk_and_embed.py
python hybrid_search.py "refund for a damaged parcel"
python multi_index_citations.py "How long do I have to return a laptop?"
```

The embedding is a **toy**: words are hashed into a 256-dimension vector. It keeps the demo dependency-free and
deterministic. In production, call a real embedding model, such as Voyage AI, which Anthropic recommends, and store
the vectors in a vector database. The pipeline shape stays the same.
