# tests · One file per task

| File | The rule it holds |
| --- | --- |
| `test_context.py` | The last answer has every amount and day; cutting look-ups alone is not enough; a request only adds to the one before; a refusal is a fact, a second try is not; nobody outside can write a facts block; a finding needs a real source; a page that was not read is not a page without clauses, and the answer names it, whatever Claude writes; a conversation sends only its job's tools, the same with every request |
| `test_errors.py` | An error is never "nothing found", and neither is an area that nobody asked about; each source's error gets the one form; only a transient error is worth the same call again; a long study is read by chapters, and what was read stays; one note for each missing right; every gap is in the report, whatever Claude writes |
| `test_exploration.py` | The explanation is true in CORE2's own code; no tool leaves the folder; a finding needs a line of a file that was read; a new process asks only for what has no answer; the coordinator never sees a file; only what rests on a changed file is taken out; an answer without a file goes back |
| `test_review.py` | An average hides a bad field; a threshold needs enough labels near it; what can't be used counts as "not read"; a new kind of form goes to a person; what has no room waits; two wrong values in a sample stop the field before anything goes on; what the queue finds is no label |
| `test_provenance.py` | The source of a figure comes from the code; a quote that isn't in its paper is not accepted; whoever repeats a figure is no second source; a conflict stays one over the end of a year; an average, a figure that was left out and a gap filled from memory go back; the report has every figure and gap, whatever Claude writes |
| `test_escalation.py` | Two customers with one name change nothing until a detail that the customer wrote fits one; Claude never sees their records; a conversation can't move to another customer; anger and doubt are no reasons, and each of the three reasons needs its proof; no rate without a rule; the note has exact amounts, and none that Claude made up; a run that breaks off reaches a person |

```bash
python -m unittest
```

**Remember:** the tests look at the backend and at what Claude was sent, not only at what it answered.
