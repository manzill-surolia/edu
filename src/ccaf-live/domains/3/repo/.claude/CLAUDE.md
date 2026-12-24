<!--
The project level: standards for every file and every developer.
  - Loaded by: Claude Code, at the start of every session,
    after the CLAUDE.md in the project's folder.
  - It is in git, so a new developer has it after the clone.
  - Parts: the standards for all files, then two imports.
  - An import's path starts from this file's folder, .claude/.
  - One kind of file: .claude/rules/. One folder: its own CLAUDE.md.
Claude Code takes comments like this one out, so they cost no context.
-->
# Standards for every file

<!-- Good practice: keep CLAUDE.md to short lines that hold everywhere and @import the longer pages, knowing that an imported page still loads at the start. -->
<!-- Bad practice: thinking @import saves context: the imported page loads with the file when the session starts, so a long import costs as much as pasting it in. -->
<!-- Step 5: -->
<!-- Two standards for every file of the shop, in every session. -->
- Write a test for every public function and component.
- Never swallow an error: handle it or raise it.
<!-- Two imports: each page loads with this file. That is tidier, not cheaper: an imported page still costs context. -->
- What an error of the shop says: @../docs/error-contract.md
- What a commit looks like: @../docs/commits.md
