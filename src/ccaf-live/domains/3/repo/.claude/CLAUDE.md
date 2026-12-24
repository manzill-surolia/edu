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

<!-- Step 5: Use the @import syntax to keep CLAUDE.md modular: what holds for every file here, the long pages imported.

     "Never swallow an error" holds in every file of the shop, so it goes here, in the one file that reaches every session of every developer. What an error says in full is a page of its own, docs/error-contract.md: this file names it with an @ and its path, and that page loads together with this file, at the start.

     Good practice: keep CLAUDE.md to short lines that hold everywhere and @import the longer pages, knowing that an imported page still loads at the start.
     Bad practice: thinking @import saves context: the imported page loads with the file when the session starts, so a long import costs as much as pasting it in.

     So the standards for every file are written here as short lines, and each longer page is imported with @path, a path that starts from this file's folder, .claude/: imports(name, text) in claude_code/files.py finds each one, and Session.load() loads it.
-->
<!-- Two standards for every file of the shop, in every session. -->
- Write a test for every public function and component.
- Never swallow an error: handle it or raise it.
<!-- Two imports: each page loads with this file. That is tidier, not cheaper: an imported page still costs context. -->
- What an error of the shop says: @../docs/error-contract.md
- What a commit looks like: @../docs/commits.md
