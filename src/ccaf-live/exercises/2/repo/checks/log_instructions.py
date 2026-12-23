"""
Hook for the InstructionsLoaded event: write down which CLAUDE.md or rule file Claude Code just loaded, and why.

checks/claude_code.py adds it to every --live session. Claude Code sends the event as JSON on stdin. The hook only
watches: it can't stop or change what is loaded.
"""

import json
import os
import sys

event = json.load(sys.stdin)
with open(os.environ["INSTRUCTIONS_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps({k: event.get(k) for k in ("file_path", "load_reason", "trigger_file_path")}) + "\n")
