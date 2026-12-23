# decomposition · Task 1.6: how a big job is split

| File | Exam page | What it does |
| --- | --- | --- |
| `audit_desk.py` | D1.6 | The program. `shape_of()` picks the shape of a job, `handle()` takes one job from start to end |
| `file_review.py` | D1.6 | The chain: one call per document, the links between them, one call across, and the dollars that wait |
| `open_question.py` | D1.6 | The adaptive plan: the map, every version of the plan, one look-up at a time, and the goal that ends the work |
| `old_desk.py` | D1.6 | The desk as it was: all documents in one request, and three steps written down beforehand |

The audit desk checks claims before Dana Cole decides about them, and it answers questions such as "why did payouts rise?".
It pays nothing. What it finds out goes to `AUDITS` in `backend/store.py`.

```
Can a finding change the next step?
   |-- yes --> adaptive plan    Q-1: why did payouts rise?
   |-- no, all steps are known
         |
         More than one kind of check?
            |-- yes --> chain         CL-306: 7 documents
            |-- no ---> single pass   CL-304: one invoice, one call
```

The size of the job is not in there. 400 files with the same two checks are a chain; one letter that was sent twice for an
unknown reason needs a plan that can change.

## The chain: CL-306

```
document 1 --> a call of its own --> points, facts --|
document 2 --> a call of its own --> points, facts --|
   ...                                               |
document 7 --> a call of its own --> points, facts --|
                                                     v
                         code links the facts by subject
                                                     |
                                                     v
          one call across: the linked facts, not the points
                                                     |
                                                     v
          AUDITS: all the points, and the dollars that wait
```

| What is wrong in the file | Where it shows | Who finds it |
| --- | --- | --- |
| Labour without hours, on INV-1, INV-4 and INV-5 | In one line of one document | The call for that document |
| The wiring was done on 3 December, the water came in on 6 December | Only in INV-2 and the statement together | The call across |
| 3 ovens are billed, 2 can't be repaired | Only in INV-3 and the assessor's report together | The call across |

The seven calls don't need each other, so they could also run side by side, as in `subagents/`. That makes a chain faster. It
doesn't make it adaptive: its steps stay the same, whatever they find.

| What goes wrong | What the desk does |
| --- | --- |
| A call is cut off or refused, or its answer has another shape | The document counts as "not read yet" and waits. It never looks like a document without points |
| The statement or the report could not be read | Every invoice waits, because nothing was compared with it |
| A document gives no fact that another one speaks about | It counts as "not compared with the others yet" and waits |

One gap stays: when Claude leaves a single fact out, code can't know that it is missing.

## The adaptive plan: Q-1

| Plan | Its steps | What the finding changed |
| --- | --- | --- |
| 1, from the map | water claims, storm claims | |
| 2 | **water invoices**, storm claims | 61 claims after 60: the number of claims doesn't explain the rise |
| 3 | **water paid twice**, storm claims | $1,410 after $1,400: the invoices don't explain it either |
| the end | storm claims, not needed | 22 claims were paid twice. 91% is explained, 80% is enough |

The steps in bold were in no plan before. This is the path of the scripted run; real Claude may take another one. Code holds
three rules on every path: a look-up runs only when it is on the plan, a cause is filed only from 80% on, and the look-ups go
into the report as evidence, whatever Claude writes as the cause.

| The old desk's mistake | What it does | What the desk does now |
| --- | --- | --- |
| All 7 documents and both checks in one request | One labour line is questioned, the same line on two other invoices is passed, and nothing between documents is found | The same instructions, split into 8 calls |
| Three steps written down before anybody saw a number | All three are done, 14% is explained, and the cause was on nobody's list | A map first, then a plan that a finding can change |

## The same ideas on the library page

| On the library page | Here |
| --- | --- |
| A pull request with 18 files in three modules | The claim file with 7 documents |
| Phase 1, a pass per file, returns local issues and the exported functions | A call per document returns points and facts |
| The call graph: which file uses which | `links()`: which documents speak about the same subject |
| Phase 2 gets the exports and the call graph, not the local findings | The call across gets the linked facts, not the points |
| The map of an old code base, before the test plan | The rise for each kind of damage, before the first plan |
| Stop at 80% coverage, not when every module has tests | Stop at 80% explained, not when the plan is empty |

The split costs calls: 8 instead of 1 for this file. The scripted Claude reads the first three documents of a request closely
and skims the rest. That stands for attention that gets thin; how much a real model misses is not measured here. A `--live`
run does the three jobs with real Claude, about 17 calls.

**Remember:** split by what you know. Known steps make a chain, an open question needs a plan that its findings can change.
