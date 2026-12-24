---
# /generate-test: write the tests for one source file, by its area's rule.
#   - Call it with the source file: /generate-test src/components/Button.tsx
#   - Loaded by: Claude Code, from .claude/commands/, when you type it.
#   - A path rule arrives after Claude's first tool call on a matching
#     file, so a test written in that call would have no rule.
#   - So it opens or creates the test file first, then writes in it.
#   - It names no convention: those are in .claude/rules/ only.
#   - $ARGUMENTS becomes the words after the command.
description: Write the test file for one source file, with the test conventions of its area
argument-hint: "[source file]"
---
Write the tests for $ARGUMENTS.

1. Read the source file. Its test file has the same name with `.test` before the ending, in the same folder.
2. Open the test file with the Read tool. If it doesn't exist, create it with the Write tool and put one comment line in
   it, no test yet. This brings the test conventions for this folder into the conversation.
3. Look for the rule from `.claude/rules/` whose `testing-` name fits this area. If you don't have one, write no
   test: say that the folder has no test rule yet, and that a file you created still has only its comment line.
4. Now write the tests in the file, by that rule only, and keep the tests that are there already. If the rule of another
   area is in the conversation too, leave it out.
