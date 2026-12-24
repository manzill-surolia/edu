# claude_code · A small model of Claude Code

The programs of this project use it to work out what Claude Code does with the files here. It is Python that follows the docs. It
calls neither Claude nor Claude Code. The programs that call Claude do so themselves.

| File | What it does |
| --- | --- |
| `session.py` | `Session`: what loads when somebody starts `claude`, and what joins when Claude opens a file |
| `files.py` | Reads the instruction files: what a clone has, frontmatter, comments, `@path` imports |
| `globs.py` | Which files a pattern under `paths:` stands for. For `[` and a leading `!` it gives an error, not a guess |
| `skills.py` | Commands and skills: who can type which, the text that Claude gets, and whether a tool call runs, asks or is denied |
| `print_mode.py` | `start(...)`: one `claude -p` of a script. The system prompt, the prompt with stdin, the turns, the data by a schema, the JSON and the exit code |
| `tools.py` | The tools Read, Glob, Grep, Edit, Write and Bash on a copy of `src/` in memory |

```
start            ~/.claude/CLAUDE.md, ~/.claude/rules/ -> CLAUDE.md, .claude/CLAUDE.md, .claude/rules/ -> CLAUDE.local.md
                 a rule with paths waits; an @path import loads with the file that names it, up to 4 hops deep
open_file(path)  the CLAUDE.md of each folder on the way to the file, then the rules whose paths match it
```

Each file loads once. A `Session` keeps one entry per file, with the names that Claude Code gives to an `InstructionsLoaded` hook:

| `load_reason` | The file loaded because |
| --- | --- |
| `session_start` | somebody started `claude` |
| `include` | the file in `parent_file_path` imports it |
| `nested_traversal` | Claude opened `trigger_file_path`, a file in its folder or below |
| `path_glob_match` | `trigger_file_path` matches one of its `globs` |

```
find(disk)                        .claude/commands/, ~/.claude/commands/, .claude/skills/, ~/.claude/skills/: a later one wins the name
prompt_for(command, typed, ...)   $ARGUMENTS, $0, a named word; then the output of each !`...` line in its place
verdict(tool, given, command)     disallowed-tools, deny -> ask -> reads in the project -> allowed-tools, allow -> accept edits -> asks
start(client, cmd, stdin, ...)    no -p: it waits for a person. With -p: one prompt, then JSON with structured_output, and an exit code
```

What the model leaves out about sessions: a company's managed CLAUDE.md, `AGENTS.md` (Claude Code reads it when a project has no CLAUDE.md), folders
above the project's folder, `.claude/rules/` in a sub-folder, imports inside a rule, a rule that `CLAUDE.local.md` imports, auto memory, the size limits, and the
question whether to allow an import from outside the project.

What it leaves out about commands: skills of a company, of plugins and in sub-folders, the skills that Claude Code brings along,
Claude starting a skill by itself, the fields `model`, `effort`, `hooks` and `paths`, `\$`, the modes `auto`, `dontAsk` and `bypassPermissions`, and the folders
that always get a question, such as `.git/`. A shell command that consists of several gets a question too, where Claude Code would look
at each part.

What it leaves out about `claude -p`: other flags than the ones in `print_mode.py` (it knows the four that set the system prompt), the cost, `--max-budget-usd`, a second try after an error of the
API, `@path` in a text on stdin (Claude Code adds that file), and that Claude Code keeps the typed words beside the command's text.

Plan mode is in `planning/plan_mode.py`, because it is a state of a conversation: Edit and Write are refused, and everything else goes by `verdict()`.
The tool AskUserQuestion is in `refine/interview.py`, because only a person can answer it.

**Remember:** the docs say what loads ([memory](https://code.claude.com/docs/en/memory)). To see it in your own session, type
`/context all`.
