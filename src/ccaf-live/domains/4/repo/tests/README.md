# tests · One file per task

| File | The rule it holds |
| --- | --- |
| `test_criteria.py` | Every review gets the rules and only their categories; with them there are fewer false positives and no problem is lost; a cut-off on confidence loses problems and keeps noise; a weakness is reported and advice is not; the place decides the level; a silent review misses everything; a review that broke off goes to a person; rules with a gap stop the run |
| `test_examples.py` | Only the examples are new between the two runs; three documents of one invoice become one record; without its example a mistake is back; an invoice is never on the pay list twice; a gap goes to a person; a problem is found and fine code left alone; no example comes from a case we compare on; an example without a reason stops the run |
| `test_extraction.py` | A reply in words is no record, a finished tool call is; the schemas keep the rules of a strict tool; the closed schema refuses the true answer and the new one takes it; without null or "other" a mistake is back; an answer without a call is asked again once; a receipt and a statement are never paid; a record that fits but doesn't add up goes to a person; extract_metadata is forced only where the model takes it, its kind picks the next tool, and only that tool is sent after it |
| `test_validation.py` | The same question again repairs nothing, and a made-up value passes; the same empty field is asked for in one document and left empty in another; a wrong value fits the schema and fails the check; an error can't be ended by changing a value; the conversation only grows; one retry, then a person; both values of a conflict reach the person, also without the flag; every credit gets to its shop, and a link to nothing goes back; what page 1 doesn't say is never paid; every review finding names a detected_pattern, and dismissals are counted by it |
| `test_batches.py` | What someone waits for goes now; a batch leaves early enough for its full 24 hours; by position a document gets another one's record, by its name never; only what failed goes out again, as calls when time is short; each cause has its repair, and what none can repair goes to a person; a long document is joined from its pages and checked as a whole; no review in time keeps the merge closed; a bad name stops the night before it costs anything; a new prompt is tried on a sample as calls, and no batch is built while one fails |
| `test_review.py` | Every file has an instance of its own; the pass across gets the code and nothing else; the check hears no level; the passes find what one pass and the author miss; a pass without an answer keeps the merge closed, and a finding that waits for a person is no empty review; the level decides and a low confidence hides nothing; a wrong claim doesn't take a real one along; the average hides the scans; what nobody has measured is checked; a jump in the sample stops the field |

```bash
python -m unittest
```

**Remember:** the tests look at what Claude was sent and at what the code counted, not at how good a reply is.
