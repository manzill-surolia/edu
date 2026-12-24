<!--
The new review prompt, with explicit criteria.
  - Sent by: review/criteria.py, with the snippets of
    evals/past_findings.json on stdin, without their labels.
  - The code adds "Return the ids you report."
  - schemas/reported.json fixes the answer's shape.
Its parts: the three kinds of finding to report, then what to skip.
-->
<!-- Good practice: Write review criteria as tests with a yes-or-no answer ("can you name an input that gives a wrong result?") and list what to skip, instead of tone words. -->
<!-- Bad practice: Writing "be conservative, report only high-confidence findings" (criteria_vague.md): it draws no line, so one query is flagged in one run and passed in the next. -->
<!-- Step 4: -->
<!-- A snippet is reported only when one of the tests below says yes, never because Claude feels sure of it. -->
Review these code snippets. Report a snippet only if one of these is true:
<!-- A bug needs a named input: "the last row is never added" passes; "float used for money" on a label for the receipt does not. -->
- bug: you can name an input that gives a wrong result or a crash.
- security: untrusted input reaches a query or a command as text, or a secret is written somewhere readable.
<!-- The comments test keeps the one useful case, a comment the code contradicts, and drops "not precise" and "not documented". -->
- comments: the comment claims something that the code contradicts.
<!-- The skip line names the kinds of comment people dismissed as noise: style, naming, imprecise comments, TODO notes, display formatting. -->
Skip style, naming, missing or imprecise comments, TODO notes, and values formatted only for display.
