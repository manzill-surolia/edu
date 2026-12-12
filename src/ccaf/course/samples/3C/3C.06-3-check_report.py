"""3C.06 · Designing Subagents for Delegation — 3 of 3: enforce the output

A subagent's report is the only thing the caller sees, so a malformed one
wastes the whole delegation. This hook checks the test-runner's final message
before it's handed back. If a required line is missing it blocks the stop and
tells the subagent what to fix; the subagent then answers again.

Save as .claude/hooks/check_report.py. Register it in one of two ways:
  - in the agent's frontmatter as a Stop hook (3C.06-1), active only while
    that subagent runs, or
  - in .claude/settings.json, matched on the agent's name:
      {"hooks": {"SubagentStop": [{"matcher": "test-runner", "hooks": [
        {"type": "command",
         "command": "python \"${CLAUDE_PROJECT_DIR}/.claude/hooks/check_report.py\""}
      ]}]}}
stop_hook_active is true once the subagent is already retrying because of a
stop hook; the check then lets it stop rather than loop.

Run: echo '{"hook_event_name": "SubagentStop", "agent_type": "test-runner",
  "stop_hook_active": false, "last_assistant_message": "All good!"}' \
  | python check_report.py
"""

# Standard library: json for the event and the reply, re to find report lines,
# sys for stdin and the exit code.
import json
import re
import sys

# The report format from 3C.06-1: every report needs these lines, and STATUS
# must be one of these values.
REQUIRED = ["STATUS", "COMMAND", "FAILURES", "LIKELY CAUSE", "NEXT STEP"]
STATUSES = {"PASS", "FAIL", "BLOCKED"}


# Step 10: lists what's wrong with a report; an empty list means it's valid.
def problems(report: str) -> list[str]:
    found = []
    # Each required field must start a line, e.g. "STATUS: PASS".
    for field in REQUIRED:
        if not re.search(rf"^{field}:", report, re.M):
            found.append(f"missing the '{field}:' line")
    # STATUS must use an agreed value, so the caller can act on it.
    status = re.search(r"^STATUS:\s*(\w+)", report, re.M)
    if status and status.group(1).upper() not in STATUSES:
        found.append(f"STATUS must be one of {', '.join(sorted(STATUSES))}")
    return found  # empty: the report is fine


# The hook: reads the stop event from stdin and blocks the stop if the report
# is malformed. Exit 0 with no output lets the subagent finish.
def main() -> int:
    event = json.load(sys.stdin)  # Step 8: the subagent stopped; here is its event
    # Step 9: already sent back once? Let it stop rather than loop.
    if event.get("stop_hook_active"):
        return 0  # already retried once for us; don't loop
    issues = problems(event.get("last_assistant_message") or "")  # Step 10
    if issues:
        # Step 11: "block" keeps the subagent working, and the reason tells it
        # what to fix. It answers again, then stops again (↺ back to step 8).
        print(json.dumps({
            "decision": "block",  # don't let it stop yet
            "reason": "Your report doesn't match the required format: "
                      + "; ".join(issues)  # every problem found
                      + ". Reply again with only the report, in the exact format.",
        }))
    return 0


# Claude Code runs this file as the hook; its exit code goes back to Claude Code.
if __name__ == "__main__":
    sys.exit(main())
