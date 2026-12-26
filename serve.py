"""Preview _site/ locally the way GitHub Pages serves it.

    python build.py && python serve.py      then open the address it prints

_site/ stands for manzill-surolia.github.io and holds one folder, this repo's site
(_site/<EXAM>/). Like Pages, /<EXAM>/some/page serves some/page.html, so the
extensionless links work locally too. An address Pages can't find (a trailing slash,
a folder with no index.html, a missing page) gets a 404 with the site's own
404.html, as on Pages. The homepage is another repo, so its link is a 404 here.
"""
from __future__ import annotations

import functools
import http.server
import io
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent / "_site"


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        local = Path(super().translate_path(path))
        url = path.split("?", 1)[0].split("#", 1)[0]
        if not url.endswith("/") and not local.exists() and local.with_name(local.name + ".html").is_file():
            return str(local.with_name(local.name + ".html"))
        return str(local)

    def send_head(self):
        url = self.path.split("?", 1)[0].split("#", 1)[0]
        local = Path(self.translate_path(self.path))
        if not local.exists() or (url.endswith("/") and not (local.is_dir() and (local / "index.html").is_file())):
            return self.not_found()
        return super().send_head()

    def not_found(self):
        page = SITE / self.path.split("/")[1] / "404.html"
        body = page.read_bytes() if page.is_file() else b"Not found"
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return io.BytesIO(body)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    handler = functools.partial(Handler, directory=str(SITE))
    for site in sorted(SITE.glob("*/")):
        print(f"serving {site} at http://localhost:{port}/{site.name}/")
    http.server.ThreadingHTTPServer(("", port), handler).serve_forever()
