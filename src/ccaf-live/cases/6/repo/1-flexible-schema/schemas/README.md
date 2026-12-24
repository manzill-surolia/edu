# schemas · The shape of a claim record

| File | Exam page | What it does |
| --- | --- | --- |
| `claim_tool.py` | C6.1 | `RIGID_TOOL` (before), `FLEXIBLE_TOOL` (after) and `schema_errors()`, the check both go through |

| | Rigid | Flexible |
| --- | --- | --- |
| Needs a value | All four fields | `claimId` only |
| The claim date | One field, ISO only | As printed, as ISO, how sure, and a note |
| No date in the form | Refused, so Claude has to put one there | `null` |
| A date that can mean two days | Fits only as a guess | ISO date `null`, `unclear`, and the reason |
| No amount yet | Refused | `null` |

| The form ... | The record says |
| --- | --- |
| doesn't have the value | `null` |
| has a value that nobody can settle | the text as printed, `null` for the ISO date, `unclear` |

`strict: true` on the rigid schema would not help. Every date would then fit, also for a form that has none: no more
rejections, more guesses.

**Remember:** every key is in `required`, so it is always there. The null type is what lets its value be missing.
