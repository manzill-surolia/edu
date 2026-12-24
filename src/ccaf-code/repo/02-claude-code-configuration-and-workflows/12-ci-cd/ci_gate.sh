#!/usr/bin/env bash
# Decides pass or fail from Claude's review, after `claude -p` in
# .github/workflows/claude-review.yml.
#
# Input: the JSON that `claude -p ... --output-format json` prints.
#   Its "result" field holds Claude's reply, asked for as a JSON verdict.
# Output: exit 0 (pass) or 1 (fail), plus a GitHub annotation per finding.
#
# Rules, in order:
#   1. The run failed (is_error true, or no result)   -> fail.
#      A crash is not a pass.
#   2. The reply is not valid JSON                      -> fail, and say so.
#   3. Any high-severity finding, or verdict "fail"     -> fail.
#   4. Otherwise                                        -> pass.
#
# Run:
#   bash ci_gate.sh claude-result.json
#   bash ci_gate.sh --demo               offline

set -euo pipefail

gate() {
  python3 - "$1" <<'PY'
import json, sys

outer = json.load(open(sys.argv[1]))
if outer.get("is_error") or not outer.get("result"):
    print("::error::Claude run did not finish; failing the build.")
    sys.exit(1)
text = outer["result"].strip().removeprefix("```json").removesuffix("```").strip()
try:
    review = json.loads(text)
except json.JSONDecodeError:
    print("::error::Claude did not return the requested JSON; failing the build.")
    sys.exit(1)
findings = review.get("findings", [])
for f in findings:
    level = "error" if f.get("severity") == "high" else "warning"
    print(f"::{level} file={f.get('file','')},line={f.get('line',0)}::{f.get('problem','')}")
high = sum(f.get("severity") == "high" for f in findings)
failed = review.get("verdict") == "fail" or high > 0
print(f"findings: {len(findings)} ({high} high) -> {'FAIL' if failed else 'PASS'}")
sys.exit(1 if failed else 0)
PY
}

if [[ "${1:-}" == "--demo" ]]; then
  tmp=$(mktemp -d)
  printf '%s' '{"is_error": false, "result": "{\"verdict\": \"pass\", \"findings\": [{\"severity\": \"low\", \"file\": \"api/refunds.py\", \"line\": 42, \"problem\": \"Missing test for zero amount\"}]}"}' > "$tmp/ok.json"
  printf '%s' '{"is_error": false, "result": "{\"verdict\": \"fail\", \"findings\": [{\"severity\": \"high\", \"file\": \"api/db.py\", \"line\": 7, \"problem\": \"SQL built with f-string\"}]}"}' > "$tmp/bad.json"
  printf '%s' '{"is_error": false, "result": "Looks good to me!"}' > "$tmp/prose.json"
  for f in ok bad prose; do
    echo "== $f.json"
    if gate "$tmp/$f.json"; then echo "   exit 0"; else echo "   exit 1"; fi
  done
  rm -rf "$tmp"
  exit 0
fi

gate "${1:?usage: ci_gate.sh <claude-result.json> | --demo}"
