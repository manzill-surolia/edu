<!--
Topic 2.1 · Claude Code architecture — tool system and execution model
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Claude Code is an agent loop: the model decides, the harness executes tools and
    feeds results back, until the model ends the turn.
  - Which built-in tools exist (Read, Write, Edit, Glob, Grep, Bash, WebFetch,
    WebSearch, Task/Agent, TodoWrite, MCP tools) and that tools are the ONLY way the
    model touches the machine.
  - The order a tool call passes through the permission layers, and which layer wins.
  - What is loaded into context at session start vs. on demand.
  - The difference between guidance (CLAUDE.md, prompts) and enforcement (settings,
    hooks): only enforcement is guaranteed.

KEY IDEAS
  - The model never "runs" anything. It emits a tool_use request; the harness decides
    whether to run it and returns a tool_result.
  - Deny rules beat allow rules. A PreToolUse hook runs before the permission rules and
    can block a call even in bypassPermissions mode.
  - Distractor: "Put 'never delete files' in CLAUDE.md to prevent deletion." Wrong: that
    is guidance. Use a deny rule or a PreToolUse hook.
  - Distractor: "Claude Code reads the whole repository at start-up." Wrong: it loads
    CLAUDE.md files and settings; it reads code on demand with Glob/Grep/Read.

RUN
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
  (see Domain 1, topic 1.1). Claude Code adds the tool implementations, the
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
  pulled in with `@path` imports (topic 2.3).
- Rules in `.claude/rules/` without a `paths:` field (topic 2.4).
- The **names and descriptions** of skills and subagents only, not their bodies
  (progressive disclosure, topics 2.7 and 2.8).
- MCP tool definitions from configured servers.

Loaded later, on demand: subdirectory CLAUDE.md files (when Claude reads a file there),
path-scoped rules (when a matching file is read), skill bodies (when a skill triggers),
and file contents (when a tool reads them).

<!--
  When the context window fills up, Claude Code auto-compacts: it summarises earlier
  turns and continues. CLAUDE.md is re-read after compaction, which is why durable
  instructions belong there rather than in an early chat message (topic 2.2, and
  Domain 5 topic 5.8).
-->
