<!--
The new review prompt, with explicit criteria.
  - Sent by: review/criteria.py, with the snippets of
    evals/past_findings.json on stdin, without their labels.
  - The code adds "Return the ids you report."
  - schemas/reported.json fixes the answer's shape.
Its parts: the three kinds of finding to report, then what to skip.
-->
<!-- Step 4: Say what to report and what to skip.
     Why: "be conservative" draws no line; words a reviewer can check do.
     - The comments rule keeps the useful case, a comment that is wrong,
       and drops the rest.
-->
Review these code snippets. Report a snippet only if one of these is true:
- bug: you can name an input that gives a wrong result or a crash.
- security: untrusted input reaches a query or a command as text, or a secret is written somewhere readable.
- comments: the comment claims something that the code contradicts.
Skip style, naming, missing or imprecise comments, TODO notes, and values formatted only for display.
