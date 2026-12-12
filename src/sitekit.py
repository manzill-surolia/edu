"""Shared URL rules for every library built into edu.manzill.com.

Each builder keeps its own internal slugs (task-3-2, scenario-1, ...) because the
content files refer to pages by them. Only the published names change:

- a task page `task-X-Y` is published as `task-X<letter>` (task-3-2 -> task-3b);
- every page sits beside index.html and assets/, with no pages/ folder;
- internal links have no .html, so the address bar shows /CCAF/task-3b
  (GitHub Pages serves task-3b.html for /CCAF/task-3b; serve.py does the same locally).

`publish()` writes a builder's pages in that layout and rewrites the links.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

TASK = re.compile(r"^task-(\d+)-(\d+)$")


def clean_slug(slug: str) -> str:
    """task-3-2 -> task-3b; any other slug is published as it is."""
    m = TASK.match(slug)
    if not m:
        return slug
    return f"task-{m.group(1)}{chr(96 + int(m.group(2)))}"


def link_rewriter(slugs: list[str]):
    """Return a function that rewrites links to the given pages in an HTML or JSON string.

    Only links to known pages change, so text that merely looks like a file name
    stays as it is:
      pages/task-3-2.html#step-1 -> task-3b#step-1
      task-3-2.html              -> task-3b
      index.html (the library home, at root or one level up) -> ./
    """
    names = "|".join(re.escape(s) for s in sorted(slugs, key=len, reverse=True))
    page = re.compile(rf"""(?<=["'])(?:\.\./)?(?:pages/)?({names})\.html(?=[#"'?])""")
    home = re.compile(r"""(?<=["'])(?:\.\./)?index\.html(?=[#"'])""")

    def rewrite(text: str) -> str:
        text = page.sub(lambda m: clean_slug(m.group(1)), text)
        text = home.sub("./", text)
        return text.replace('"../assets/', '"assets/')

    return rewrite


def reset(site: Path) -> None:
    """Remove generated output from site/ (pages, data, index), keeping site/assets."""
    for sub in ("pages", "data"):
        shutil.rmtree(site / sub, ignore_errors=True)
    for f in site.glob("*.html"):
        f.unlink()
    (site / "data" / "pages").mkdir(parents=True, exist_ok=True)


def page_file(site: Path, slug: str) -> Path:
    """Where a page is written: site/<clean slug>.html."""
    return site / f"{clean_slug(slug)}.html"
