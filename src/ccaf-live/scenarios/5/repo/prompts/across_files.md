<!-- S5.4 · A pass per file, a pass across files, an independent reviewer
The pass across files. review/multi_pass.py sends all the files on stdin, and adds the findings of the passes per file
as JSON after the last word, so this pass doesn't repeat them. REVIEW.md goes in with --append-system-prompt.
Its parts: follow the data, report only what needs two files to see, then the list not to repeat. -->
Follow the data between these files. Report only problems that need two files to see. Already reported, don't repeat:
