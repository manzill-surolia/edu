# provenance · Task 5.6: every figure keeps its source and its date

| File | Exam page | What it does |
| --- | --- | --- |
| `board_report.py` | D5.6 | The program. `BoardReport` has the papers read, lets Claude write, and puts source and dates next to every figure |
| `read_paper.py` | D5.6 | One paper in, findings out. `Finding` is the record that goes through all steps. A quote that isn't in the paper is not accepted |
| `compare.py` | D5.6 | `part_of()`: do the figures agree, disagree, or come from different times? `origins()`: who only repeats somebody else? |
| `synthesis.py` | D5.6 | The report in a fixed shape with five required parts, and the check of each entry against its findings |
| `old_synthesis.py` | D5.6 | The report as it was: a claim and a number from each paper, and nothing about where they come from |

The papers are in `backend/papers.py`. `backend/planning.py` is the table of another team, which loads the report's data.

```
seven papers
   |
   v
read_paper(): Claude finds the figure and copies its sentence,
   |          code looks for it in the paper, and adds name, link and day
   v
Finding: claim, value, quote, method, repeats | source, link, both dates
   |                                                      |
   v                                                      |
part_of(): code compares the figures of each question     |
   |                                                      |
   v                                                      |
write_entries(): Claude writes one entry for each         |
   |             question, code checks it                 |
   v                                                      v
the report: Claude's sentences, and under them every figure with its source
```

## What the figures of one question can be

| Part of the report | When | In this run |
| --- | --- | --- |
| `well_established` | The figures are equal, and at least two sources have them on their own | A personal loan: 8.1% from the State Bulletin and from the market study |
| `contested` | The figures differ, and the data are less than 12 months apart | The savings rate: 3.1% or 2.4% |
| `changed_over_time` | The figures differ, and the data are at least 12 months apart | Banking by phone: 31% in 2021, 58% in 2026 |
| `one_source` | Only one source has the figure, also when others repeat it | None |
| `coverage_gaps` | No paper that was read answers the question | Credit unions |

For the savings rate, 3.1% stands in two papers and 2.4% in one. A count of papers would let 3.1% win. But the newspaper has its figure from the
Rate Portal Index, so it is one source against one. Which figure is better depends on the question: the first is what a new customer is offered,
the second is what the banks pay on average. The board has to know both.

A paper has two dates. The market study came out in April, and its data are from January to March. `measured` is the date that counts for a
comparison. If the paper doesn't say it, the day on which the paper came out has to do.

## In code, and only in the prompt

| In code | Only in the system prompt |
| --- | --- |
| The quote stands in the paper word for word, and the figure in the quote | That the claim says the same as the quote, and answers the question |
| Name, link and day of the paper | That Claude notices a source that the quote doesn't name |
| What is contested, and what is a gap | Why two sources differ |
| Every figure is in the text, and no number that no finding has | That the text doesn't mix up which source says what |
| A finding that fails twice is left out, and the report says so under NOT READ | |
| An entry that fails twice is left out. The figures and their sources stay | |

The last text on the right is why the text names no source. Code writes the sources, so the figure and its source are always from
the same record.

The scripted Claude makes two slips: a shortened quote, and an average in its first draft. How often a real model does that is not measured here. A
`--live` run has only the part after the fix, about 8 calls.

## What the API can do itself

With [citations](https://platform.claude.com/docs/en/build-with-claude/citations) you send a paper as a `document` block, and Claude's answer comes
with the exact passages behind it (`cited_text`) and their place in the paper. The API takes these words from the document, so nobody has to
look for them again. Citations don't work together with structured outputs: such a request gets an error 400. This program needs fixed fields, so it
asks for the quote and looks for it itself.

## Where this differs from the library page

- The page's agents return a `confidence` with each finding. It says how sure Claude is and not where a figure comes from, so there is none here. What a
  confidence is worth is Task 5.5.
- The page's synthesis agent decides what is contested. Here code compares the figures first and says so in the request, because values and dates can be
  compared exactly.
- The page forces a tool call with `tool_choice`. That is the exam's answer. Newer models, among them the default here, Claude Opus 5.6, answer it with an error 400. Here
  structured outputs give the same fixed fields.
- The page stops with an error when a report has no gap at all. Here an empty list of gaps is fine when every question has a finding, because code knows it.
- The page puts the rule about dates into `.claude/rules/`. Rules guide Claude Code when it edits the code. They don't check any finding. Here the
  shape has the field, and `problems()` checks the date.

**Remember:** what the first step drops, no later step can bring back. So claim, words, source and date travel in one record.
