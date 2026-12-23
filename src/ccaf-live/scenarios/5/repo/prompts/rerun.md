<!-- S5.5 · No repeated comments after a push, and tests that add something
The review after the next push. review/rerun.py sends the code of that push on stdin, and adds the findings already
posted as JSON after "Earlier findings:". The answer's shape is schemas/earlier.json added to schemas/findings.json.
Its parts: a status for each earlier finding, then only the problems that are new. -->
The code on stdin is the latest push. For each earlier finding, say if it is fixed or still_open.
In findings, report only problems that are not in this list. Earlier findings:
