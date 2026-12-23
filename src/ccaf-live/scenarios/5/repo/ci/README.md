# ci · What decides, and what can wait until morning

| File | Exam page | What it does |
| --- | --- | --- |
| `pipeline.py` | S5.6 | A dry run on your computer: the workflow, the gate, and which jobs suit a batch |
| `gate.py` | S5.6 | Turns `review.json` into an exit code. The workflow runs it |
| `nightly_batch.py` | S5.6 | One batch request per source file, with a `custom_id` each, so only the failed ones are sent again |

| | `claude -p`, now | Message Batches API |
| --- | --- | --- |
| Result | In minutes | Within 24 hours, no sooner promised |
| Price | Normal | Half |
| Can run your own tools along the way | Yes | No: one request, one answer |
| Reads `CLAUDE.md` by itself | Yes, unless `--bare` | No: put the text in the prompt |
| Good for | The check before a merge: a developer waits | Overnight and weekly work: nobody waits |

**Remember:** if someone waits for the answer, don't batch it.
