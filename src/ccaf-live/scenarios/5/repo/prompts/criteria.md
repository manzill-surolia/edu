<!-- Step 4: Say what to report and what to skip, with the line drawn in words a reviewer could check. The comments rule keeps the useful case, a comment that is wrong, and drops the rest. -->
Review these code snippets. Report a snippet only if one of these is true:
- bug: you can name an input that gives a wrong result or a crash.
- security: untrusted input reaches a query or a command as text, or a secret is written somewhere readable.
- comments: the comment claims something that the code contradicts.
Skip style, naming, missing or imprecise comments, TODO notes, and values formatted only for display.
