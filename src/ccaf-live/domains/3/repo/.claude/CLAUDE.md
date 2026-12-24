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

<!-- Step 5: Put what holds for every file here, plus its imports.
     Why: this file reaches every session of every developer.
     - An import (@path) loads together with this file.
     - That is tidier, not cheaper: it still costs context.
-->
- Write a test for every public function and component.
- Never swallow an error: handle it or raise it.
- What an error of the shop says: @../docs/error-contract.md
- What a commit looks like: @../docs/commits.md
