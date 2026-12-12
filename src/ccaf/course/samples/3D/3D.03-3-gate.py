"""3D.03 · Claude Code in CI/CD Pipelines — 3 of 3: the gate

Turns the JSON that `claude -p --output-format json --json-schema ...` prints
into a CI result:
  - fails if the run itself didn't finish (is_error, a subtype other than
    "success", or no structured_output), so a crashed review can't pass;
  - prints each finding, as a GitHub annotation when running in Actions;
  - adds a summary table to the job page ($GITHUB_STEP_SUMMARY);
  - exits 1 if any finding is at or above FAIL_ON (default: high).
The JSON schema lives here too (--schema), so the workflow and the gate can't
drift apart.

Run: python 3D.03-3-gate.py review.json   (gate a saved result)
     python 3D.03-3-gate.py --schema      (print the schema for --json-schema)
     python 3D.03-3-gate.py --run         (review this repo's last commit with
     your local Claude Code login, then gate it)
"""

# Standard library only, so the gate runs on any CI runner with Python.
import json        # the claude result and the schema
import os          # GITHUB_ACTIONS, FAIL_ON, GITHUB_STEP_SUMMARY
import shutil      # finds the claude CLI for --run
import subprocess  # git and claude, for --run
import sys
from pathlib import Path

# Severity levels from least to most serious; the index is the rank.
SEVERITY = ["low", "medium", "high"]
# The answer's shape, passed to claude --json-schema. Keeping it here keeps the
# workflow and the gate in step.
SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},  # a short overall verdict
        "findings": {"type": "array", "items": {  # one item per problem
            "type": "object",
            "properties": {
                "severity": {"type": "string", "enum": SEVERITY},  # low, medium or high
                "file": {"type": "string"},  # where the problem is...
                "line": {"type": "integer"},  # ...and on which line
                "message": {"type": "string"},  # what's wrong and how to fix it
            },
            "required": ["severity", "file", "line", "message"],  # no partial findings
        }},
    },
    "required": ["summary", "findings"],  # both top-level fields, always
}


# Turns claude's JSON result into a CI result: 0 passes the job, 1 fails it.
def gate(result: dict) -> int:
    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"  # annotations need Actions
    review = result.get("structured_output")  # the schema-checked answer
    # Step 8: a run that didn't finish fails the gate, so a crash can't pass.
    if result.get("is_error") or result.get("subtype") != "success" or not review:
        message = (f"Claude review didn't finish: {result.get('subtype')} "
                   f"{(result.get('result') or '')[:200]}")
        print(f"::error::{message}" if in_actions else message)  # an annotation in Actions
        return 1
    # Findings at or above FAIL_ON fail the job; the rest are warnings.
    threshold = SEVERITY.index(os.environ.get("FAIL_ON", "high"))  # 0, 1 or 2
    failing = [f for f in review["findings"]
               if SEVERITY.index(f["severity"]) >= threshold]
    print(f"{review['summary']}\n")
    # Step 9: one line per finding. In Actions, ::error and ::warning lines
    # become annotations on the PR's files.
    for f in review["findings"]:
        level = "error" if f in failing else "warning"  # only errors fail the job
        if in_actions:  # GitHub's workflow-command syntax
            print(f"::{level} file={f['file']},line={f['line']}::{f['message']}")
        else:  # plain text when run locally
            print(f"[{f['severity']}] {f['file']}:{f['line']}  {f['message']}")
    # Step 10: a summary table on the job's page, when Actions provides the file.
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        rows = "".join(f"| {f['severity']} | `{f['file']}:{f['line']}` | "  # one row each
                       f"{f['message']} |\n" for f in review["findings"])
        Path(summary).write_text(  # Markdown, rendered on the job page
            f"## Claude review\n\n{review['summary']}\n\n| Severity | Where | "
            f"Problem |\n|---|---|---|\n{rows}\nCost: "
            f"${result.get('total_cost_usd', 0):.2f}\n", encoding="utf-8")
    # Step 11: report the count, and fail the job if anything is at or above FAIL_ON.
    print(f"\n{len(failing)} finding(s) at or above "
          f"'{SEVERITY[threshold]}'; cost ${result.get('total_cost_usd', 0):.4f}")
    return 1 if failing else 0


# --run: the workflow's Steps 5-7 on your machine, using your Claude Code login.
def run_locally() -> dict:
    """The workflow's review step, minus --bare (which needs an API key)."""
    # Step 5: the last commit's changes, in the file the prompt names.
    diff = subprocess.run(["git", "diff", "HEAD~1"], capture_output=True,
                          text=True, encoding="utf-8").stdout
    Path("pr.diff").write_text(diff, encoding="utf-8")  # the prompt reads this file
    try:
        # Step 6: the same prompt and limits as the workflow, plus no MCP servers
        # and no saved session.
        out = subprocess.run(
            [shutil.which("claude") or "claude", "-p",  # headless: one prompt, one answer
             "Review the change in pr.diff for bugs and security problems. Read "
             "the changed files for context. Report only real problems, each "
             "with the file and line.", "--output-format", "json",  # a JSON result
             "--json-schema", json.dumps(SCHEMA), "--tools", "Read,Grep,Glob",
             "--allowedTools", "Read,Grep,Glob", "--permission-mode", "dontAsk",  # read-only
             "--max-turns", "15", "--max-budget-usd", "1.00",  # hard limits
             "--strict-mcp-config", "--no-session-persistence"],  # no MCP, nothing saved
            capture_output=True, text=True, encoding="utf-8").stdout  # Step 7: the JSON
    finally:
        Path("pr.diff").unlink(missing_ok=True)  # clean up even if claude fails
    return json.loads(out) if out.strip().startswith("{") else {"subtype": "no output"}


# Three modes: --schema prints the schema for the workflow, --run reviews the
# last commit locally, and a file path gates a saved result (what CI does).
if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "--help"
    if arg == "--schema":
        print(json.dumps(SCHEMA))  # the workflow passes this to --json-schema
    elif arg == "--run":
        sys.exit(gate(run_locally()))
    elif arg == "--help":
        print(__doc__)  # the module docstring is the help text
    else:
        sys.exit(gate(json.loads(Path(arg).read_text(encoding="utf-8"))))  # CI's path
