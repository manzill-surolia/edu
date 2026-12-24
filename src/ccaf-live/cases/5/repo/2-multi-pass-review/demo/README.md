# demo · A stand-in for the claude command, so the project runs without a key

| File | Used by |
| --- | --- |
| `stand_in.py` | `review/multi_pass.py` without `--live`, and the tests |

It gets the same command and the same text as Claude Code would, and returns the same kind of JSON. Inside are nine
findings, six inside one file and three between two files. A finding is reported only when every line it needs is in the
text that was sent. The third finding between files repeats two local ones, so the merge has something to drop.

A request with many files and every question gets an uneven review: files 1 and 2 in detail, a shallow remark for
files 6, 7, 9 and 10, and a line reported in file 8 but not in file 12. We wrote it that way to act out the case study's problem.

**Remember:** scripted replies prove what each request held and what the code did with the answers. They don't prove that
one long review is worse. Run it with `--live` to see that for yourself.
