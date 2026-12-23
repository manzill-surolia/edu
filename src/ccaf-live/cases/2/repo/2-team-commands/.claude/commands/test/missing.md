---
# C2.2 · /test:missing: lists the tests that a function still needs
# Type the file, then the function: /test:missing src/lib/due-date.ts dueDate
# The file is in the sub-folder test/, so the folder comes in front of the name: /test:missing, not /missing.
# $0 is the first word you type and $1 the second: positions count from 0. Give both, because a position
# with no word stays in the text as it is.
description: List the tests that are missing for one function
argument-hint: "[file] [function]"
disallowed-tools: Edit Write NotebookEdit
---
List the tests that a function still needs.
File: $0, function: $1

1. Read the file and the test file beside it.
2. Write down what the function does for ordinary input, at its limits and for bad input.
3. Take away what a test covers already.

Answer with one line per missing test: a name for the test, the input and the result you expect. Put the test
that would find the most likely bug first. Write no code.
