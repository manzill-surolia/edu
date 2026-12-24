# backend · Where a claim ends up

| File | What it does |
| --- | --- |
| `store.py` | The saved records, the claims a person has, and the requests that were paid for, in memory |

| Name | What it holds |
| --- | --- |
| `SAVED` | Claim id → its record |
| `READY` | Claim id → when it was saved. This shows how long a reviewer waited |
| `WITH_PERSON` | Claim id → why there is no record |
| `BILLED` | Path → requests that Claude answered. Errored, expired and canceled requests are free |

An answer without a record is paid for, too: Claude did answer. A refusal is counted as well, although some
[refusals before any output](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/pricing) are free.

**Remember:** every claim ends in `SAVED` or in `WITH_PERSON`. A claim in neither got lost.
