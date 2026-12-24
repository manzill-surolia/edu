#!/usr/bin/env bash
# Walks through project setup, session resume and context management.
#
#   - /init drafts a CLAUDE.md; you then edit it by hand.
#   - --continue and --resume reopen a saved session (history, not files).
#   - /compact keeps a summary of the thread; /clear starts empty.
#   - Durable facts go in CLAUDE.md, which reloads every session.
#
# Run:
#   bash session_continuity.sh         print the walkthrough (safe, offline)
#   bash session_continuity.sh --run   also run the headless steps
#                                      (needs Claude Code and a login)

set -euo pipefail

RUN=0
[[ "${1:-}" == "--run" ]] && RUN=1

# step: print a heading, the command, and the explanation. With --run, also execute
# the command when it is safe to run non-interactively.
step() {
  local title="$1" cmd="$2" why="$3" runnable="${4:-no}"
  printf '\n== %s\n   $ %s\n' "$title" "$cmd"
  printf '%s\n' "$why" | sed 's/^/   /'
  if [[ $RUN -eq 1 && "$runnable" == "yes" ]]; then
    eval "$cmd" || echo "   (command failed; continuing)"
  fi
}

# ---------------------------------------------------------------------------
# 1. Project setup
#    /init reads the repository (build files, README, folder layout) and writes a
#    first CLAUDE.md with build/test commands and conventions it found. Treat it
#    as a draft: delete the generic parts and add what only your team knows.
#    Commit CLAUDE.md and .claude/settings.json so every teammate gets the same
#    setup; keep personal things in CLAUDE.local.md and settings.local.json.
# ---------------------------------------------------------------------------
step "Create a starter CLAUDE.md" \
  "claude   # then type: /init" \
  "Interactive. /init scans the repo and drafts CLAUDE.md. Review and trim it, then commit it."

step "Check which memory files are loaded" \
  "claude   # then type: /memory" \
  "Lists the CLAUDE.md files in effect (user, project, local) and opens one in your editor."

# ---------------------------------------------------------------------------
# 2. Session continuity
#    Every session is written to disk (under ~/.claude/projects/). Three ways back:
#      claude -c / --continue     most recent session in this directory
#      claude -r / --resume       interactive picker, or --resume <session-id>
#      /resume                    the same picker from inside a session
#    In scripts, capture the session_id from --output-format json and pass it to
#    --resume so the next call continues the same conversation.
# ---------------------------------------------------------------------------
step "Continue the last conversation" \
  "claude --continue" \
  "Reopens the most recent session in this folder with its full message history."

step "Pick an older conversation" \
  "claude --resume" \
  "Shows recent sessions; choose one. With an ID: claude --resume <session-id>."

step "Headless call that returns a session id" \
  "claude -p 'List the top-level folders and what each is for.' --output-format json --max-turns 3 | head -c 600" \
  "The JSON result carries session_id, cost and turn count. Save session_id to resume later." \
  yes

step "Continue headlessly" \
  "claude -c -p 'Now name the folder with the most files.' --max-turns 3" \
  "-c with -p adds a turn to the last session without opening the UI." \
  yes

# ---------------------------------------------------------------------------
# 3. Context management inside a session
#    The window is finite. Watch it, and act before quality drops:
#      /context             a breakdown: system prompt, tools, memory files, messages
#      /compact [focus]     summarise history; optional focus says what to keep
#      /clear               empty history; CLAUDE.md is loaded again, nothing else
#      /cost                tokens and cost so far
#    Auto-compaction happens near the limit anyway; compacting yourself at a
#    natural break (task done, before a new phase) gives a better summary.
# ---------------------------------------------------------------------------
step "See what fills the context window" \
  "claude   # then type: /context" \
  "Shows how many tokens each part uses. Large MCP tool lists and long CLAUDE.md files show up here."

step "Compact, keeping what matters" \
  "claude   # then type: /compact keep the failing test names and the plan" \
  "Replaces old turns with a summary. Same task continues with a smaller history."

step "Start fresh for an unrelated task" \
  "claude   # then type: /clear" \
  "Drops the conversation. Use it between unrelated tasks; old context only distracts."

printf '\nDone. Re-run with --run to execute the headless steps.\n'
