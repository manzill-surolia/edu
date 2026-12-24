<!--
The pass across files.
  - Sent by: review/multi_pass.py, with all the files on stdin.
  - REVIEW.md goes in with --append-system-prompt.
Its parts: follow the data; report only what needs two files to see.
It doesn't get the per-file findings: a list of what was found draws
attention to the same places. The code removes repeats afterwards.
-->
Follow the data between these files. Report only problems that need two files to see.
