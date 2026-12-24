<!--
The review after the next push.
  - Sent by: review/rerun.py, with the code of that push on stdin.
  - The code adds the findings already posted, as JSON after
    "Earlier findings:".
  - The answer's shape: schemas/earlier.json added to
    schemas/findings.json.
Its parts: a status for each earlier finding, then only new problems.
-->
The code on stdin is the latest push. For each earlier finding, say if it is fixed or still_open.
In findings, report only problems that are not in this list. Earlier findings:
