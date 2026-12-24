<!-- S5.4 · A pass per file, a pass across files, an independent reviewer
The pass across files. review/multi_pass.py sends all the files on stdin. REVIEW.md goes in with --append-system-prompt.
Its parts: follow the data, and report only what needs two files to see. It doesn't get the findings of the passes per
file: a list of what was found draws attention to the same places. The code removes repeats afterwards. -->
Follow the data between these files. Report only problems that need two files to see.
