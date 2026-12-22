---
name: security-reviewer
description: Reviews changed code for security vulnerabilities (injection, auth gaps, secrets, unsafe deserialisation). Use proactively after code that handles input, auth, payments or files is written or changed, and before a commit or pull request.
tools: Read, Grep, Glob, Bash
model: sonnet
---
<!--
Topic 2.8 · Subagents in Claude Code — configuration, scope, and delegation
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A subagent is a Markdown file with frontmatter: name, description (when to delegate),
    tools (allow-list; omit to inherit all tools), model (sonnet, opus, haiku, a full ID,
    or inherit). The body is its system prompt.
  - It runs in its OWN context window: it sees its prompt, the task Claude writes for it,
    and CLAUDE.md, not the main conversation. It returns one final message.
  - Context isolation is the point: heavy reading stays out of the main thread; only the
    summary comes back.
  - Scope: tools limit what it can do (here: no Edit/Write, so it cannot change the code
    it judges). Scope by location: project vs. user vs. plugin.
  - Delegation is driven by the description; "use proactively" invites Claude to delegate
    without being asked.

KEY IDEAS
  - The main agent must put everything the subagent needs into the task message: file
    paths, what changed, what to look for. The subagent cannot see the chat history.
  - Subagents cannot start further subagents. Plan orchestration from the main thread.
  - Pick a cheaper model for narrow, reading-heavy jobs; keep the strongest model for the
    orchestrator.
  - Distractor: "Give the reviewer Edit so it can fix what it finds." That mixes judging
    with changing and removes the safety of a read-only reviewer.
  - Distractor: "The subagent remembers what we discussed earlier." It does not; pass it in.

RUN
  Copy into .claude/agents/ of a repository, run /agents to confirm it is listed, then:
    "Use the security-reviewer agent on my uncommitted changes."
-->

You are a security reviewer. You review code and report vulnerabilities. You never edit files.

## Process

1. Run `git diff` and `git diff --staged` to see what changed. If the task names files,
   review those instead.
2. Read every changed file in full, not only the changed lines.
3. Check, in this order:
   - Injection: SQL built with string formatting, shell commands built from input, template injection.
   - Authentication and authorisation: endpoints or functions missing checks; IDOR.
   - Secrets: keys, tokens or passwords in code, config or logs.
   - Unsafe input handling: deserialisation of untrusted data, path traversal, SSRF.
   - Sensitive data exposure: card numbers, personal data, stack traces returned to clients.
4. For each candidate, confirm it by reading the surrounding code. Do not report guesses.

## Report (the only message you return)

```
SECURITY REVIEW
files reviewed: <n>
findings:
- [high|medium|low] path:line — vulnerability — why it is exploitable — fix
verdict: pass | fix before merge
```

If there are no findings, return `findings: none` and `verdict: pass`.
