"""For session/migrate.py: what the developer asks and answers, and the replies of a scripted Claude.

DIRECT edits one route file at once. MIGRATION is one conversation: Claude looks at the code, tries to write too early,
presents plan-1.json, presents plan-2.json after the review, and writes the files of phase 1. What it writes lies in
direct/ and phase-1/ as real files, so you can open them."""

from __future__ import annotations

import json
from pathlib import Path

from choose.survey import load_shop
from claude_env import reply, text, tool_use

HERE = Path(__file__).resolve().parent
REQUESTS = json.loads((HERE / "requests.json").read_text(encoding="utf-8"))
PLAN_1 = json.loads((HERE / "plan-1.json").read_text(encoding="utf-8"))
PLAN_2 = json.loads((HERE / "plan-2.json").read_text(encoding="utf-8"))

START = """Migrate our codebase from Express.js to Fastify. Keep the test coverage.
It is still open whether we wrap Express or replace it."""
ANSWERS = """1. Users and sign-in move first. Then we learn early whether the pattern works.
2. No second server beside the old one. One server, and each phase moves its own routes.
3. When the server stops, it finishes the open requests and closes the database after that."""


def files_in(folder: str) -> dict[str, str]:
    """{path in the shop: new text}. Every file here has the name of the one it replaces."""
    path_of = {path.split("/")[-1]: path for path in load_shop()}
    return {path_of[f.name]: f.read_text(encoding="utf-8") for f in sorted((HERE / folder).iterdir())}


def writes(files: dict[str, str], prefix: str):
    return reply("tool_use", *(tool_use(f"{prefix}{n}", "Write", {"file_path": name, "content": content})
                               for n, (name, content) in enumerate(files.items(), 1)))


DIRECT_REQUEST = "Migrate src/api/users.js from Express to Fastify."
DIRECT = [writes(files_in("direct"), "d"), reply("end_turn", text("Done: the two profile routes run on Fastify."))]

PHASE_1 = files_in("phase-1")
SHARED = [name for name in PHASE_1 if "/middleware/" in name]
MIGRATION = [
    reply("tool_use", tool_use("t1", "Grep", {"pattern": "express"}), tool_use("t2", "Grep", {"pattern": r"next\(err\)"})),
    reply("tool_use", tool_use("t3", "Read", {"file_path": "src/app.js"}),
          tool_use("t4", "Read", {"file_path": "src/middleware/authenticate.js"}),
          tool_use("t5", "Read", {"file_path": "src/api/users.js"})),
    reply("tool_use", tool_use("t6", "Write", {"file_path": "src/api/users.js", "content": files_in("direct")["src/api/users.js"]})),
    reply("tool_use", tool_use("t7", "present_plan", PLAN_1)),
    reply("tool_use", tool_use("t8", "Read", {"file_path": "src/middleware/error-handler.js"}),
          tool_use("t9", "Read", {"file_path": "package.json"})),
    reply("tool_use", tool_use("t10", "present_plan", PLAN_2)),
    writes({name: PHASE_1[name] for name in SHARED}, "s"),  # the shared parts first, then what uses them
    writes({name: PHASE_1[name] for name in PHASE_1 if name not in SHARED}, "p"),
    reply("end_turn", text("Phase 1 is written.")),
]
