# tests · One file per task

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_memory.py` | D3.1 | Every developer has every standard for every file of the app; a new one gets nothing from a home folder; no standard is written twice; a folder's file reaches no other folder; a rule reaches a new one; an import from a home folder works for its owner only; the onboarding page names what loads and nothing else; every path in the instructions exists |
| `test_commands.py` | D3.2 | A team command reaches everybody, a personal one its owner; Claude gets a line at the start and the text on use; a fork gives back its answer and nothing it read; a locked tool stays locked in every mode, until the turn ends; a deny rule holds for every way to the file; an ask rule asks even when an allow rule covers the command; a missing word changes nothing; a shell line that may not run stops the command; a turn without words is no answer |
| `test_rules.py` | D3.3 | Each kind of file brings its own rules and no others, by a list written by hand; a wrong pattern changes nothing, and the check names the files; a pattern that lists today's folders is wrong too; a file per area without `paths` makes no start smaller; a copy in CLAUDE.md hides a rule that never loads; two rules that match both load; moving a part loses no text |
| `test_planning.py` | D3.4 | Each sign alone is enough for a plan; a ticket without a place is an error and not a small one; in plan mode no Edit, Write, `rm` or subagent changes a file, and an allow rule can still let a shell command through; a plan with a hole goes back; after the yes, only files of the plan change; what Explore reads stays out; the plan in git names every file once |
| `test_refine.py` | D3.5 | Three examples go into the request and seven records stay out of it; code that learned the examples by heart fails; a failure goes back with input, expected and got; the cases end the loop, not Claude's word; a turn that was cut off isn't finished; bugs that share a field go together, and one without a field is an error; no file before Claude's first question is answered, and another answer gives another cache |
| `test_ci.py` | D3.6 | Only `-p` makes a run end; the workflows run the same commands as the program; a step has the key or GitHub's token, never both; the scripts of a review run where no file of the pull request is; data that doesn't fit goes back to Claude; a run without data is no result, whatever its exit code; a finding beside the diff stops no comment; the second review repeats nothing; the list says what each test covers; a new test never replaces an old test, a fixture or a constant; the standards reach a run in the pipeline, and not with `--bare`; a new job has no session to go on with |

```bash
python -m unittest
```

The shop's own tests are next to its code in `src/` and need its packages: see `src/README.md`.

**Remember:** the tests look at what is in context and at what a run changed. They don't say how well Claude follows it.
