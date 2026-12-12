"""Preview _site/ locally the way GitHub Pages serves it.

    python build.py && python serve.py      then open http://localhost:8000/

Like Pages, /CCAF/task-3b serves CCAF/task-3b.html and /CCAF/ serves
CCAF/index.html, so the extensionless links work locally too.
"""
from __future__ import annotations

import functools
import http.server
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent / "_site"


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        local = Path(super().translate_path(path))
        if not local.exists() and local.with_name(local.name + ".html").is_file():
            return str(local.with_name(local.name + ".html"))
        return str(local)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    handler = functools.partial(Handler, directory=str(SITE))
    print(f"serving {SITE} at http://localhost:{port}/")
    http.server.ThreadingHTTPServer(("", port), handler).serve_forever()
