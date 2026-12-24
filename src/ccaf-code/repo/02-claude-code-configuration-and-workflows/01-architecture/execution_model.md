<!--
How Claude Code runs a task: the agent loop, tools and permissions.

  - Each tool call passes the permission check before it runs.
  - What loads into the context, and when.
  - Auto-compaction when the context window fills up.

Run:
  Reference file, not executable.
-->

# How Claude Code executes a task

## 1. The agent loop

```
 user prompt
     │
     ▼
 ┌──────────────────────────────────────────────────────────────┐
 │  MODEL  reads: system prompt + CLAUDE.md files + history       │
 │         decides: answer now, or request a tool call            │
 └───────────────┬──────────────────────────────────────────────┘
                 │ tool_use {name, input}
                 ▼
 ┌──────────────────────────────────────────────────────────────┐
 │  HARNESS  permission pipeline (section 3)                      │
 │           runs the tool if allowed                             │
 └───────────────┬──────────────────────────────────────────────┘
                 │ tool_result {output | error}
                 ▼
          back to the MODEL ─── repeats until stop_reason = end_turn
```

<!--
  The three phases Anthropic describes for Claude Code are:
    gather context  (Glob, Grep, Read, WebFetch, subagents)
    take action     (Edit, Write, Bash, MCP tools)
    verify results  (run tests, linters, re-read the diff)
  The loop is the same one you would write yourself against the Messages API
  (see 01-agentic-architecture-and-orchestration/01-foundations/
  action_loop.py). Claude Code adds the tool implementations, the
  permission system, context management (auto-compaction) and session storage.
-->

## 2. The tool system

| Tool | What it does | Needs permission by default? |
| --- | --- | --- |
| Read, Glob, Grep | Read files, find files, search content | No (inside the project) |
| Edit, Write, NotebookEdit | Change files | Yes (unless acceptEdits mode or an allow rule) |
| Bash | Run a shell command | Yes, per command pattern |
| WebFetch, WebSearch | Read the web | Yes, per domain |
| Task / Agent | Start a subagent with its own context window | No |
| TodoWrite | Keep a visible task list | No |
| `mcp__<server>__<tool>` | Tools from connected MCP servers | Yes |

<!--
  Tools are the model's only hands. That is why "restrict what Claude can do" questions
  are always answered by restricting TOOLS: permission rules, --allowedTools /
  --disallowedTools on the command line, the `tools:` list of a subagent, or the
  `allowed-tools:` list of a slash command or skill.
  Rule syntax: ToolName(specifier), for example
    Bash(npm test:*)       any command starting with "npm test"
    Read(./.env)           one file
    Edit(src/**)           a glob
    WebFetch(domain:docs.anthropic.com)
    mcp__github__create_issue
-->

## 3. The permission pipeline (in order)

1. **PreToolUse hooks** run first. Exit code 2 (or a JSON `deny` decision) blocks the
   call, whatever the rules or mode say.
2. **Deny rules** (`permissions.deny`). A match blocks the call. Deny always beats allow.
3. **Ask rules** (`permissions.ask`). A match forces a prompt even if an allow rule matches.
4. **Permission mode**: `default`, `acceptEdits` (file edits auto-approved), `plan`
   (read-only, no edits or commands), `bypassPermissions` (skips prompts; deny rules and
   hooks still apply).
5. **Allow rules** (`permissions.allow`). A match runs the call without asking.
6. Otherwise **prompt the user**. In headless mode (`-p`) nobody can answer, so the call
   is denied: that is why CI runs must list `--allowedTools` up front.

<!--
  Settings precedence (highest first), which decides WHERE a rule comes from:
    1. managed policy settings (IT-deployed, cannot be overridden)
    2. command-line arguments
    3. .claude/settings.local.json   (personal, gitignored)
    4. .claude/settings.json         (project, committed)
    5. ~/.claude/settings.json       (user)
  Permission arrays merge across these files; a deny anywhere still wins.
-->

## 4. What is in context when a session starts

- Claude Code's own system prompt and tool definitions.
- Every CLAUDE.md file from managed policy, user, project and local scope, plus files
  pulled in with `@path` imports (see 03-claude-md-hierarchy/).
- Rules in `.claude/rules/` without a `paths:` field (see 04-path-rules/).
- The **names and descriptions** of skills and subagents only, not their bodies
  (progressive disclosure; see 07-skills/ and 08-subagents/).
- MCP tool definitions from configured servers.

Loaded later, on demand: subdirectory CLAUDE.md files (when Claude reads a file there),
path-scoped rules (when a matching file is read), skill bodies (when a skill triggers),
and file contents (when a tool reads them).

<!--
  When the context window fills up, Claude Code auto-compacts: it summarises earlier
  turns and continues. CLAUDE.md is re-read after compaction, which is why durable
  instructions belong there rather than in an early chat message (see
  02-project-setup/ and 06_compaction_and_memory.py in folder 05).
-->
