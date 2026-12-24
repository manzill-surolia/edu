# refine · The sample and the prompt

| File | Exam page | What it does |
| --- | --- | --- |
| `loop.py` | C5.3 | The program: a round, the missing section, the next round, then the batch |
| `sample.py` | C5.3 | `pick()` takes one pull request of every area, `try_sample()` is one round, `enough()` is the gate |
| `request.py` | C5.3 | The request for one pull request, and the reading of the answer |
| `standards.py` | C5.3 | The old three lines, and `.claude/CLAUDE.md` with the sections that are named |

| The checks say | Section that is added | If that is not enough |
| --- | --- | --- |
| own data | Fixtures | |
| repeat | Existing tests | |
| edge case | Edge cases, in words | Examples, with values and results |

| | Refine on the sample | Refine on the batch |
| --- | --- | --- |
| A round costs | 5 direct requests, the price of 10 | 200, then what failed |
| You see the result | after minutes | after up to 24 hours |

The sections were written by a person who read the failed tests. The program adds them one after the other, so you can see
what each one does. If no section is left and the sample still fails, it stops, and the next rule is yours to write.

**Remember:** change the prompt for what the checks found, not for what might go wrong. Then run the same five again.
