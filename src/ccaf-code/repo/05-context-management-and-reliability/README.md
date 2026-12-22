# Domain 5 · Context Management & Reliability (15%)

This folder covers the eight syllabus topics of Domain 5. They all ask one question: what goes into the context window,
where it sits, and what it costs.

| Topic | File | Runs offline |
| --- | --- | --- |
| 5.1 Context window architecture — tokens, limits, and cost tradeoffs | `01_context_window_budget.py` | yes (default) |
| 5.2 The lost-in-the-middle effect — evidence and mitigation | `02_lost_in_the_middle.py` | yes (default) |
| 5.3 RAG architecture — chunking, embedding, and the retrieval pipeline | `03-rag/chunk_and_embed.py` | yes (stdlib only) |
| 5.4 Semantic search, BM25, and hybrid retrieval | `03-rag/hybrid_search.py` | yes (stdlib only) |
| 5.5 Multi-index RAG, production hardening, and citation | `03-rag/multi_index_citations.py` | yes (stdlib only) |
| 5.6 Prompt caching — eligibility rules, cache placement, and cost impact | `04_prompt_caching.py` | yes (default) |
| 5.7 Batch API — 50% cost savings, 24-hour window, and workload design | `05_batch_api.py` | yes (default) |
| 5.8 Long-conversation coherence, compaction, and session memory | `06_compaction_and_memory.py` | yes (default) |

## How to run

```bash
pip install -r ../requirements.txt      # only needed for --live
python 01_context_window_budget.py          # offline demo, no key needed
python 01_context_window_budget.py --live   # calls the Claude API
```

For `--live`, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`. The model comes from the `CLAUDE_MODEL`
environment variable, default `claude-opus-5-6`.

## The ideas that tie the domain together

- **The window is a budget, not a bucket.** Current models take 1M input tokens. Every token you send costs money
  and time, and adds noise. Put in what the task needs and leave the rest out.
- **Position matters.** Facts buried in the middle of a long context are used less reliably than facts at the start
  or end. Put long documents first and the question last.
- **Retrieve rather than stuff.** RAG adds only the relevant chunks, with ids you can cite.
- **Pay once for what repeats.** Prompt caching makes a stable prefix cheap. The Batch API halves the price of work
  that can wait.
- **Long sessions need a memory plan.** Compaction summarises old turns. A scratchpad file keeps decisions across sessions.
