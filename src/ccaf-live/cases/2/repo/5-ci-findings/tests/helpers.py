"""For the tests: a review with the issues you name, the result of a run around it, and the pretend GitHub."""

import json

from ci.diff_lines import read_diff
from ci.github_api import PretendGitHub
from demo import pull_request_87 as demo

SHOWN = read_diff(demo.DIFF)[1]
AUTH, BOOKINGS = "src/api/auth.js", "src/api/bookings.js"


def issue(line=10, severity="HIGH", category="bug", message="It breaks.", **more) -> dict:
    return {"line": line, "severity": severity, "category": category, "message": message, **more}


def review(*issues, path=AUTH, status="CHANGES_REQUESTED") -> dict:
    return {"summary": "A change.", "files": [{"path": path, "issues": list(issues)}], "overall_status": status}


def result(**fields) -> str:
    """What the command prints for a finished run. Name a field to change it."""
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "", **fields})


def github() -> PretendGitHub:
    return PretendGitHub(demo.REPO, demo.NUMBER, demo.COMMIT, SHOWN)
