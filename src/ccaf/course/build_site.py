"""Generate the CCAF course guide site from the Word document.

JSON under site/data is the source of truth; the HTML pages are rendered from
it at build time so the site also works when opened straight off disk, where
browsers refuse to fetch() local JSON.
"""

from __future__ import annotations

import ast
import hashlib
import html
import inspect
import io
import json
import re
import shutil
import textwrap
import tokenize
from pathlib import Path

from guide_parse import DOC, parse

HERE = Path(__file__).parent
SITE = HERE / "site"
SAMPLES = HERE / "samples"

# samples/1A/1A.01.py, samples/2B/2B.03-client.ts: the lecture ref leads the name.
SAMPLE_NAME = re.compile(r"^(?P<ref>[0-9A-Za-z]+\.\d{2})(?=[-.])")
LANGS = {
    ".py": "Python", ".ipynb": "Notebook", ".ts": "TypeScript", ".tsx": "TypeScript",
    ".js": "JavaScript", ".mjs": "JavaScript", ".json": "JSON", ".jsonl": "JSON Lines",
    ".md": "Markdown", ".sh": "Bash", ".ps1": "PowerShell", ".yaml": "YAML",
    ".yml": "YAML", ".toml": "TOML", ".xml": "XML", ".html": "HTML", ".sql": "SQL",
    ".txt": "Text", ".go": "Go", ".java": "Java", ".cs": "C#", ".rs": "Rust",
}
HASH_COMMENTS = {".yml", ".yaml", ".toml", ".sh", ".ps1"}
SLASH_COMMENTS = {".js", ".mjs", ".ts", ".tsx", ".go", ".java", ".cs", ".rs"}


def asset_version() -> str:
    """Content hash so a rebuild never serves stale CSS/JS from browser cache."""
    h = hashlib.sha256()
    for name in ("app.css", "app.js"):
        h.update((SITE / "assets" / name).read_bytes())
    return h.hexdigest()[:10]


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    f = HERE / ".env"
    if not f.exists():
        return env
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip("\"'")
    return env


def ai_config(env: dict[str, str]) -> dict:
    key = env.get("GEMINI_API_KEY", "").strip()
    if not key:
        return {}
    return {
        "provider": "gemini",
        "model": env.get("GEMINI_MODEL", "").strip() or "gemini-2.5-flash",
        "key": key,
    }


# ---------------------------------------------------------------- comment colouring
# Each function returns (start, end) offsets of the comments in a sample's text.


def _python_comments(text: str) -> list[tuple[int, int]]:
    """# comments plus docstrings (a string that is a statement on its own)."""
    starts = [0]
    for line in text.split("\n"):
        starts.append(starts[-1] + len(line) + 1)

    def off(rc: tuple[int, int]) -> int:
        return starts[rc[0] - 1] + rc[1]

    skip = {tokenize.NL, tokenize.COMMENT, tokenize.ENCODING}
    toks = list(tokenize.generate_tokens(io.StringIO(text).readline))
    code = [t for t in toks if t.type not in skip]
    spans = [(off(t.start), off(t.end)) for t in toks if t.type == tokenize.COMMENT]
    boundary = {tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}
    for i, t in enumerate(code):
        if t.type != tokenize.STRING:
            continue
        before = code[i - 1].type if i else tokenize.NEWLINE
        after = code[i + 1].type if i + 1 < len(code) else tokenize.ENDMARKER
        if before in boundary and after in (tokenize.NEWLINE, tokenize.ENDMARKER):
            spans.append((off(t.start), off(t.end)))
    return spans


def _hash_comments(text: str, start: int = 0) -> list[tuple[int, int]]:
    """# to end of line, outside quotes, at line start or after whitespace."""
    spans, pos = [], start
    for line in text.split("\n"):
        quote = None
        for i, ch in enumerate(line):
            if quote:
                if ch == quote:
                    quote = None
            elif ch in "\"'" and (i == 0 or not line[i - 1].isalnum()):
                quote = ch
            elif ch == "#" and (i == 0 or line[i - 1].isspace()):
                spans.append((pos + i, pos + len(line)))
                break
        pos += len(line) + 1
    return spans


def _markdown_comments(text: str) -> list[tuple[int, int]]:
    """<!-- --> blocks, plus # lines inside a leading YAML frontmatter block."""
    spans = [m.span() for m in re.finditer(r"<!--.*?-->", text, re.S)]
    if text.startswith("---\n"):
        end = text.find("\n---", 3)
        if end != -1:
            spans += _hash_comments(text[4:end], 4)
    return spans


def _slash_comments(text: str) -> list[tuple[int, int]]:
    """// and /* */ outside string literals."""
    spans, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch in "\"'`":
            j = i + 1
            while j < n and text[j] != ch:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j == -1 else j
            spans.append((i, j))
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            spans.append((i, j))
            i = j
        else:
            i += 1
    return spans


def highlight(text: str, suffix: str) -> str:
    """Escape a sample for <code>, wrapping its comments in <span class="tok-c">."""
    suffix = suffix.lower()
    try:
        if suffix == ".py":
            spans = _python_comments(text)
        elif suffix == ".md":
            spans = _markdown_comments(text)
        elif suffix in HASH_COMMENTS:
            spans = _hash_comments(text)
        elif suffix in SLASH_COMMENTS:
            spans = _slash_comments(text)
        else:
            spans = []
    except (tokenize.TokenError, SyntaxError):
        spans = []
    out, pos = [], 0
    for s, e in sorted(spans):
        if s < pos:  # overlapping span: keep the first
            continue
        out.append(E(text[pos:s]) + '<span class="tok-c">' + E(text[s:e]) + "</span>")
        pos = e
    out.append(E(text[pos:]))
    return "".join(out)


# ---------------------------------------------------------------- samples


def find_samples() -> tuple[dict[str, list[Path]], list[Path]]:
    """Lecture ref -> sample files in name order, plus files that match nothing."""
    found: dict[str, list[Path]] = {}
    stray: list[Path] = []
    if not SAMPLES.is_dir():
        return found, stray
    for f in sorted(SAMPLES.rglob("*")):
        if not f.is_file() or f.name.startswith(".") or f.name.lower() == "readme.md":
            continue
        m = SAMPLE_NAME.match(f.name)
        if m:
            found.setdefault(m.group("ref").upper(), []).append(f)
        else:
            stray.append(f)
    # The plain <ref>.<ext> file leads; <ref>-<name> variants follow by name.
    for files in found.values():
        files.sort(key=lambda f: (f.name[len(SAMPLE_NAME.match(f.name)[0])] != ".", f.name.lower()))
    return found, stray


# ---------------------------------------------------------------- explainers
# A sample's header comment carries labelled paragraphs (format: samples/README.md):
#   Problem: ...   Solution: ...   Flow: one lane per line, "a -> b -> c", optional
#   "Label:" prefix, trailing ↺ loops back to the lane's first step.   Run: ...

HEADER_LABEL = re.compile(r"^(Problem|Solution|Flow|Run):[ \t]*(.*)$")
FLOW_LANE = re.compile(r"^(?:(?P<label>[^:>]{1,24}):\s+)?(?P<steps>.+)$")
LOOP_MARK = "↺"
MAX_LANES, MAX_STEPS = 4, 6


def header_text(f: Path, text: str) -> str | None:
    """The leading comment: a docstring, a <!-- --> block, or # lines."""
    suffix = f.suffix.lower()
    if suffix == ".py":
        try:
            return ast.get_docstring(ast.parse(text))
        except SyntaxError:
            return None
    if suffix == ".md":
        body = text.lstrip()
        if body.startswith("<!--"):
            end = body.find("-->")
            return inspect.cleandoc(body[4:end]) if end != -1 else None
        if text.startswith("---\n"):
            end = text.find("\n---", 3)
            front = text[4:end].split("\n") if end != -1 else []
            return "\n".join(re.sub(r"^# ?", "", ln) for ln in front if ln.startswith("#"))
        return None
    if suffix in HASH_COMMENTS:
        lines = []
        for ln in text.split("\n"):
            if not ln.startswith("#"):
                break
            lines.append(re.sub(r"^# ?", "", ln))
        return "\n".join(lines)
    return None


def header_sections(header: str) -> dict[str, list[str]]:
    """Labelled paragraphs. Each ends at a blank line or at the next label."""
    out: dict[str, list[str]] = {}
    current = None
    for line in header.split("\n"):
        m = HEADER_LABEL.match(line)
        if m:
            current = m.group(1)
            out[current] = [m.group(2)] if m.group(2).strip() else []
        elif not line.strip():
            if current and out[current]:
                current = None
        elif current:
            out[current].append(line)
    return out


def parse_flow(lines: list[str], ref: str, warnings: list[str]) -> list[dict]:
    """Flow lines -> lanes of steps, numbered 1..N across lanes in reading order."""
    lanes: list[dict] = []
    n = 0
    for line in (ln.strip() for ln in lines):
        m = FLOW_LANE.match(line)
        label, steps = (m["label"] or "").strip(), m["steps"].strip()
        loop = steps.endswith(LOOP_MARK)
        if loop:
            steps = steps[: -len(LOOP_MARK)].rstrip()
        parts = [s.strip() for s in steps.split("->")]
        if len(parts) < 2 or not all(parts):
            warnings.append(f"{ref}: Flow line needs two or more steps joined by '->': {line!r}")
            continue
        if len(parts) > MAX_STEPS:
            warnings.append(f"{ref}: Flow lane has {len(parts)} steps (keep it to {MAX_STEPS})")
        lane = {"label": label, "loop": loop, "steps": []}
        for text in parts:
            n += 1
            lane["steps"].append({"n": n, "text": text})
        lanes.append(lane)
    if len(lanes) > MAX_LANES:
        warnings.append(f"{ref}: Flow has {len(lanes)} lanes (keep it to {MAX_LANES})")
    return lanes


def explainer(ref: str, files: list[Path], report: dict) -> dict | None:
    """Problem / Solution / Flow from the first sample file whose header has all three."""
    for f in files:
        header = header_text(f, f.read_text(encoding="utf-8"))
        sections = header_sections(header) if header else {}
        if not all(k in sections for k in ("Problem", "Solution", "Flow")):
            continue
        lanes = parse_flow(sections["Flow"], ref, report["warnings"])
        if not lanes:
            continue
        problem = " ".join(ln.strip() for ln in sections["Problem"])
        solution = " ".join(ln.strip() for ln in sections["Solution"])
        flow_text = [
            (f'{lane["label"]}: ' if lane["label"] else "")
            + " → ".join(f'{s["n"]}. {s["text"]}' for s in lane["steps"])
            + (f' ↺ back to {lane["steps"][0]["n"]}' if lane["loop"] else "")
            for lane in lanes
        ]
        return {
            "kind": "explainer",
            "lines": [f"Problem: {problem}", f"How it's solved: {solution}", "Flow:", *flow_text],
            "ref": ref,
            "problem": problem,
            "solution": solution,
            "lanes": lanes,
        }
    return None


def sample_blocks(lecture: dict, folder: str, samples: dict[str, list[Path]],
                  report: dict) -> list[dict]:
    files = samples.get(lecture["ref"].upper(), [])
    if not files:
        return [{
            "kind": "placeholder",
            "lines": [],
            "ref": lecture["ref"],
            "path": f'samples/{folder}/{lecture["ref"]}.<ext>',
        }]
    intro = explainer(lecture["ref"], files, report)
    report["explained" if intro else "missing"].append(lecture["ref"])
    code = [
        {
            "kind": "code",
            "lines": f.read_text(encoding="utf-8").rstrip("\n").splitlines(),
            "ref": lecture["ref"],
            "file": f.relative_to(HERE).as_posix(),
            "lang": LANGS.get(f.suffix.lower(), f.suffix.lstrip(".").upper() or "Text"),
        }
        for f in files
    ]
    return ([intro] if intro else []) + code


def attach_samples(page: dict, samples: dict[str, list[Path]], report: dict) -> None:
    """Put each lecture's explainer and code (or its placeholder) after its description."""
    out: list[dict] = []
    pending = None
    for b in page["blocks"]:
        if pending and b["kind"] in ("lecture", "assessment", "heading"):
            out.extend(sample_blocks(pending, page["serial"], samples, report))
            pending = None
        out.append(b)
        if b["kind"] == "lecture":
            pending = b
    if pending:
        out.extend(sample_blocks(pending, page["serial"], samples, report))
    page["blocks"] = out


# ---------------------------------------------------------------- collect


def collect() -> tuple[dict, list[dict], dict]:
    guide = parse(HERE / DOC)
    samples, _ = find_samples()
    pages = guide["pages"]
    report: dict[str, list[str]] = {"explained": [], "missing": [], "warnings": []}
    for i, p in enumerate(pages, 1):
        p["index"] = i
        attach_samples(p, samples, report)
        lectures = [b for b in p["blocks"] if b["kind"] == "lecture"]
        p["lectures"] = len(lectures)
        p["sampled"] = sum(1 for b in lectures if b["ref"].upper() in samples)
        # The nav filter also matches lecture titles, not just the module name.
        p["search"] = " ".join(
            [p["serial"], p["title"]] + [f'{b["ref"]} {b["title"]}' for b in lectures]
        ).lower()
    return guide, pages, report


# ---------------------------------------------------------------- rendering

E = lambda s: html.escape(s, quote=False)  # noqa: E731
A = lambda s: html.escape(s, quote=True)  # noqa: E731

PAYLOAD_KEYS = ("index", "serial", "title", "group", "slug", "meta", "source", "blocks")


def href(anchor: str | None, anchors: dict) -> str | None:
    target = anchors.get(anchor) if anchor else None
    if not target:
        return None
    slug, hid = target
    return f"{slug}.html" + (f"#{hid}" if hid else "")


def render_table(b: dict, anchors: dict) -> str:
    rows = b["rows"]
    links = b.get("links") or [[None] * len(r) for r in rows]
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    links = [r + [None] * (width - len(r)) for r in links]
    keep = [c for c in range(width) if any(r[c].strip() for r in rows)]

    def cell(text: str, anchor: str | None) -> str:
        url = href(anchor, anchors)
        return f'<a href="{A(url)}">{E(text)}</a>' if url else E(text)

    head, *body = [[r[c] for c in keep] for r in rows]
    _, *body_links = [[r[c] for c in keep] for r in links]
    th = "".join(f"<th>{E(c)}</th>" for c in head)
    trs = "".join(
        "<tr>" + "".join(f"<td>{cell(c, a)}</td>" for c, a in zip(r, ra)) + "</tr>"
        for r, ra in zip(body, body_links)
    )
    return (
        f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead>'
        f"<tbody>{trs}</tbody></table></div>"
    )


def render_explainer(b: dict) -> str:
    """Problem / solution cards, then the flow as lanes of numbered steps.

    app.js adds .is-playing when the flow scrolls into view; app.css then lights the
    steps up in order (--i is each step's 0-based position across all lanes). The arrow
    to the next step belongs to the step it leaves, so its moving dot is never dimmed.
    """
    labelled = any(lane["label"] for lane in b["lanes"])
    lanes = []
    for lane in b["lanes"]:
        last_k = len(lane["steps"]) - 1
        steps = "".join(
            f'<li class="flow-step" style="--i:{s["n"] - 1}">'
            f'<b class="flow-n">{s["n"]}</b><span class="flow-text">{E(s["text"])}</span>'
            + ('<span class="flow-arrow" aria-hidden="true"></span>' if k < last_k else "")
            + "</li>"
            for k, s in enumerate(lane["steps"])
        )
        first, last = lane["steps"][0]["n"], lane["steps"][-1]["n"]
        loop = (
            f'<span class="flow-loop" style="--i:{last}"><span>↺ back to {first}</span></span>'
            if lane["loop"] else ""
        )
        label = f'<span class="flow-label">{E(lane["label"])}</span>' if labelled else ""
        lanes.append(
            f'<div class="flow-lane{" is-loop" if lane["loop"] else ""}">{label}'
            f'<div class="flow-track" style="--n:{len(lane["steps"])}">'
            f'<ol class="flow-steps">{steps}</ol>{loop}</div></div>'
        )
    cls = "flow has-labels" if labelled else "flow"
    return (
        f'<section class="explainer" aria-label="{A(b["ref"])} problem and solution">'
        '<div class="ps">'
        f'<div class="ps-cell ps-problem"><h3>Problem</h3><p>{E(b["problem"])}</p></div>'
        f'<div class="ps-cell ps-solution"><h3>How it\'s solved</h3><p>{E(b["solution"])}</p></div>'
        "</div>"
        f'<figure class="{cls}" aria-label="{A(b["ref"])} flow">'
        f'<figcaption class="flow-head"><span>Flow</span>'
        '<button class="flow-replay" type="button">Replay ▶</button></figcaption>'
        f'<div class="flow-lanes">{"".join(lanes)}</div></figure></section>'
    )


def render_blocks(blocks: list[dict], anchors: dict) -> tuple[str, list[dict]]:
    out: list[str] = []
    toc: list[dict] = []
    for b in blocks:
        kind = b["kind"]
        if kind == "heading":
            toc.append({"id": b["id"], "text": b["lines"][0], "level": 1})
            out.append(f'<h2 id="{b["id"]}" class="doc-h">{E(b["lines"][0])}</h2>')
        elif kind == "lecture":
            toc.append({"id": b["id"], "text": f'{b["ref"]} · {b["title"]}', "level": 1})
            out.append(
                f'<h2 id="{b["id"]}" class="doc-h lecture-h">'
                f'<span class="lecture-ref">{E(b["ref"])}</span>'
                f'<span class="lecture-title">{E(b["title"])}</span>'
                f'<span class="lecture-dur">{E(b["duration"])}</span></h2>'
            )
        elif kind == "assessment":
            toc.append({"id": b["id"], "text": b["title"], "level": 1})
            out.append(
                f'<p id="{b["id"]}" class="doc-h assessment">'
                f'<span class="assessment-kind">{E(b["label"])}</span>{E(b["title"])}</p>'
            )
        elif kind == "prose":
            cls = ' class="is-empty"' if b.get("empty") else ""
            out.append(f"<p{cls}>" + "<br>".join(E(ln) for ln in b["lines"]) + "</p>")
        elif kind == "note":
            out.append('<p class="note">' + "<br>".join(E(ln) for ln in b["lines"]) + "</p>")
        elif kind == "list":
            items = "".join(f"<li>{E(ln)}</li>" for ln in b["lines"])
            out.append(f'<ul class="doc-list">{items}</ul>')
        elif kind == "explainer":
            out.append(render_explainer(b))
        elif kind == "code":
            body = highlight("\n".join(b["lines"]), Path(b["file"]).suffix)
            out.append(
                f'<figure class="code"><figcaption class="code-label">'
                f'<span>{E(b["file"])}</span><span class="code-lang">{E(b["lang"])}</span>'
                '</figcaption><button class="copy" type="button" '
                'aria-label="Copy code">Copy</button>'
                f"<pre><code>{body}</code></pre></figure>"
            )
        elif kind == "placeholder":
            out.append(
                '<figure class="code code--placeholder"><pre><code>'
                f'# {E(b["ref"])} · Sample code coming soon\n'
                f'# Add {E(b["path"])} and rebuild.'
                "</code></pre></figure>"
            )
        elif kind == "table":
            out.append(render_table(b, anchors))
    return "\n".join(out), toc


def render_toc(toc: list[dict]) -> str:
    groups: list[tuple[dict, list[dict]]] = []
    for t in toc:
        if t["level"] == 1 or not groups:
            groups.append((t, []))
        else:
            groups[-1][1].append(t)

    def link(t: dict) -> str:
        return f'<a href="#{t["id"]}" class="toc-link">{E(t["text"])}</a>'

    items = []
    for top, subs in groups:
        sub = "".join(f"<li>{link(s)}</li>" for s in subs)
        items.append(
            f"<li>{link(top)}" + (f'<ul class="toc-sub">{sub}</ul>' if sub else "") + "</li>"
        )
    return f"<ul>{''.join(items)}</ul>"


def render_nav(pages: list[dict], current: str | None) -> str:
    parts: list[str] = []
    last_group = None
    for p in pages:
        if p["group"] != last_group:
            if last_group is not None:
                parts.append("</ul></section>")
            parts.append(
                f'<section class="nav-group"><h3 class="nav-group-title">'
                f'{E(p["group"])}</h3><ul class="nav-list">'
            )
            last_group = p["group"]
        cls = " is-current" if p["slug"] == current else ""
        href_ = f'{p["slug"]}.html' if current else f'pages/{p["slug"]}.html'
        parts.append(
            f'<li><a class="nav-link{cls}" href="{href_}" '
            f'data-search="{A(p["search"])}">'
            f'<span class="nav-serial">{E(p["serial"])}</span>'
            f'<span class="nav-title">{E(p["title"])}</span></a></li>'
        )
    parts.append("</ul></section>")
    return "".join(parts)


SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%234f46e5'/><text x='16' y='23' font-size='19' font-weight='700' fill='white' text-anchor='middle' font-family='system-ui,sans-serif'>C</text></svg>">
<!-- Inter (text) and JetBrains Mono (code) everywhere; offline, app.css falls back to system fonts. -->
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400..700&family=JetBrains+Mono:wght@400..600&display=swap">
<link rel="stylesheet" href="{root}assets/app.css?v={ver}">
<script>try{{document.documentElement.dataset.theme=localStorage.getItem('ccaf-theme')||'light'}}catch(e){{}}</script>
</head>
<body>
<header class="topbar">
  <button class="icon-btn nav-toggle" id="navToggle" aria-label="Toggle index" aria-expanded="false">
    <span class="bars"></span>
  </button>
  <a class="brand" href="{root}index.html">
    <span class="brand-mark">CCAF</span>
    <span class="brand-sub">Course Content Guide</span>
  </a>
  <div class="spacer"></div>
  <label class="search-wrap">
    <input id="navFilter" type="search" placeholder="Filter {count} pages…" autocomplete="off">
  </label>
  {ai_toggle}
  <button class="icon-btn" id="themeToggle" aria-label="Toggle theme">
    <span class="sun">☀</span><span class="moon">◑</span>
  </button>
</header>
<div class="progress"><span id="progressBar"></span></div>
<div class="layout">
  <nav class="rail rail-left" id="railLeft" aria-label="Index">
    <div class="rail-inner">{nav}</div>
  </nav>
  <main class="content" id="content">{main}</main>
  <aside class="rail rail-right" id="railRight" aria-label="Assistant">
    <div class="rail-inner">{aside}</div>
  </aside>
</div>
<div class="scrim" id="scrim"></div>
{data}
<script src="{root}assets/app.js?v={ver}"></script>
</body>
</html>
"""

# Opens the assistant rail where it is collapsed into a drawer (narrow screens).
AI_TOGGLE = (
    '<button class="icon-btn ai-toggle" id="aiToggle" aria-label="Ask about this page" '
    'aria-expanded="false">Ask</button>'
)

AI_PANEL = """<div class="ai-card">
  <div class="ai-head">
    <span class="ai-dot" id="aiDot"></span>
    <h3>Ask about this page</h3>
  </div>

  <div id="aiSetup">
    <p class="ai-note">Connect a model to ask questions about this page. The full
    page is already embedded as JSON and will be sent as context.</p>
    <button type="button" class="ai-btn primary" id="aiConnect">Add your API key</button>
  </div>

  <form id="aiForm" class="ai-form" hidden>
    <label class="ai-label">Provider
      <select id="aiProvider">
        <option value="openai">OpenAI</option>
        <option value="claude">Claude</option>
        <option value="groq">Groq</option>
        <option value="gemini">Gemini</option>
        <option value="grok">Grok</option>
      </select>
    </label>
    <label class="ai-label">Model
      <input id="aiModel" type="text" autocomplete="off" spellcheck="false">
    </label>
    <label class="ai-label">API key
      <input id="aiKey" type="password" autocomplete="off" spellcheck="false" placeholder="Paste key">
    </label>
    <label class="ai-check"><input type="checkbox" id="aiRemember"> Remember on this device</label>
    <p class="ai-warn">Unchecked, the key is kept in memory for this tab only.
    Remembering stores it in this browser's localStorage, where any script on
    this origin could read it — avoid on shared machines.</p>
    <div class="ai-row">
      <button type="submit" class="ai-btn primary">Connect</button>
      <button type="button" class="ai-btn" id="aiCancel">Cancel</button>
    </div>
  </form>

  <div id="aiChat" hidden>
    <div class="ai-conn">
      <span id="aiConn"></span>
      <button type="button" class="ai-link" id="aiForget">Forget</button>
    </div>
    <div class="ai-log" id="aiLog"></div>
    <form class="ai-ask" id="aiAsk">
      <textarea id="aiInput" rows="3" placeholder="Ask a question about this module…"></textarea>
      <button type="submit" class="ai-btn primary" id="aiSend">Ask</button>
    </form>
  </div>

  <p class="ai-status" id="aiStatus"></p>
</div>"""


def page_html(p: dict, pages: list[dict], nav: str, anchors: dict, config: dict, ver: str) -> str:
    body, toc = render_blocks(p["blocks"], anchors)
    total = len(pages)
    prev_p = pages[p["index"] - 2] if p["index"] > 1 else None
    next_p = pages[p["index"]] if p["index"] < total else None

    pager = []
    if prev_p:
        pager.append(
            f'<a class="pager-link prev" href="{prev_p["slug"]}.html">'
            f'<span class="pager-dir">Previous</span>'
            f'<span class="pager-name">{E(prev_p["serial"])} · {E(prev_p["title"])}</span></a>'
        )
    else:
        pager.append("<span></span>")
    if next_p:
        pager.append(
            f'<a class="pager-link next" href="{next_p["slug"]}.html">'
            f'<span class="pager-dir">Next</span>'
            f'<span class="pager-name">{E(next_p["serial"])} · {E(next_p["title"])}</span></a>'
        )
    else:
        pager.append("<span></span>")

    toc_html = ""
    if toc:
        toc_html = (
            '<details class="toc" open><summary>On this page</summary>'
            f"{render_toc(toc)}</details>"
        )

    meta = f'{E(p["meta"])} <span class="sep">/</span> ' if p["meta"] else ""
    main = f"""<article class="doc">
  <p class="eyebrow">{E(p["group"])} <span class="sep">/</span> {p["index"]} of {total}</p>
  <h1 class="doc-title"><span class="serial-chip">{E(p["serial"])}</span>{E(p["title"])}</h1>
  <p class="source">{meta}Source: {E(p["source"]["doc"])} <span class="sep">/</span> {E(p["source"]["section"])}</p>
  {toc_html}
  <div class="prose">{body}</div>
  <nav class="pager">{"".join(pager)}</nav>
</article>"""

    payload = json.dumps({k: p[k] for k in PAYLOAD_KEYS}, ensure_ascii=False).replace("</", "<\\/")

    data = f'<script type="application/json" id="ccaf-page">{payload}</script>'
    if config:
        cfg = json.dumps(config, ensure_ascii=False).replace("</", "<\\/")
        data += f'\n<script type="application/json" id="ccaf-config">{cfg}</script>'

    return SHELL.format(
        title=E(f'{p["serial"]}: {p["title"]} — CCAF Course Guide'),
        desc=A(f'{p["group"]} {p["serial"]}: {p["title"]}'),
        root="../",
        ver=ver,
        count=total,
        ai_toggle=AI_TOGGLE,
        nav=nav,
        main=main,
        aside=AI_PANEL,
        data=data,
    )


def card_meta(p: dict) -> str:
    if p["lectures"]:
        # "7 lectures • 42m 42s • 1 assessment" -> duration is the second field.
        bits = p["meta"].split(" • ")
        duration = bits[1] if len(bits) > 1 else ""
        n = p["lectures"]
        parts = [f"{n} lecture" + ("" if n == 1 else "s"), duration, f'{p["sampled"]}/{n} samples']
        return " · ".join(x for x in parts if x)
    bits = []
    for kind, word in (("table", "table"), ("list", "list")):
        n = sum(1 for b in p["blocks"] if b["kind"] == kind)
        if n:
            bits.append(f"{n} {word}" + ("" if n == 1 else "s"))
    return " · ".join(bits) or "text only"


# "136 lectures" -> 136 / lectures; "15h 3m total length" -> 15h 3m / total length.
STAT_ITEM = re.compile(r"^(?P<value>\d+(?:h \d+m|h|m|s)?)\s+(?P<label>.+)$")
# "Exam format: 60 questions • 2 hours" -> one wide tile labelled "Exam format".
STAT_LINE = re.compile(r"^(?P<label>[^:•]+):\s*(?P<value>.+)$")


def hero_stats(lines: list[str]) -> tuple[list[str], list[dict]]:
    """Split the cover's lede lines into plain text and stat tiles."""
    text: list[str] = []
    tiles: list[dict] = []
    for line in lines:
        labelled = STAT_LINE.match(line)
        if labelled:
            value = " · ".join(v.strip() for v in labelled["value"].split("•"))
            tiles.append({"value": value, "label": labelled["label"].strip(), "wide": True})
        elif "•" in line:
            for item in (s.strip() for s in line.split("•")):
                m = STAT_ITEM.match(item)
                value, label = (m["value"], m["label"]) if m else (item, "")
                tiles.append({"value": value, "label": label, "wide": False})
        else:
            text.append(line)
    return text, tiles


def render_hero_stats(tiles: list[dict], sampled: int, lectures: int) -> str:
    out = []
    for t in tiles:
        cls = "stat stat--wide" if t["wide"] else "stat"
        out.append(f'<div class="{cls}"><dt>{E(t["label"])}</dt><dd>{E(t["value"])}</dd></div>')
    pct = round(100 * sampled / lectures) if lectures else 0
    out.append(
        '<div class="stat stat--wide stat--progress"><dt>Sample code</dt>'
        f"<dd>{sampled} / {lectures} lectures</dd>"
        f'<span class="meter" role="progressbar" aria-label="Lectures with sample code" '
        f'aria-valuemin="0" aria-valuemax="{lectures}" aria-valuenow="{sampled}">'
        f'<span style="width:{pct}%"></span></span></div>'
    )
    return f'<dl class="hero-stats">{"".join(out)}</dl>'


def index_html(guide: dict, pages: list[dict], nav: str, ver: str) -> str:
    cards = []
    last_group = None
    for p in pages:
        if p["group"] != last_group:
            if last_group is not None:
                cards.append("</div></section>")
            group_meta = f'<p class="group-meta">{E(p["part_meta"])}</p>' if p["part_meta"] else ""
            cards.append(
                f'<section class="group"><h2 class="group-title">{E(p["group"])}'
                f'<span class="group-count">{sum(1 for q in pages if q["group"] == p["group"])}</span>'
                f'</h2>{group_meta}<div class="card-grid">'
            )
            last_group = p["group"]
        cards.append(
            f'<a class="card" href="pages/{p["slug"]}.html">'
            f'<span class="card-serial">{E(p["serial"])}</span>'
            f'<span class="card-title">{E(p["title"])}</span>'
            f'<span class="card-meta">{E(card_meta(p))}</span></a>'
        )
    cards.append("</div></section>")

    cover = guide["cover"]
    eyebrow, heading, *lede = cover if len(cover) >= 2 else ["", "Course Content Guide"]
    lectures = sum(p["lectures"] for p in pages)
    sampled = sum(p["sampled"] for p in pages)
    text, tiles = hero_stats(lede)
    if tiles:
        stats = render_hero_stats(tiles, sampled, lectures)
    else:  # a cover with no stat lines keeps the single-column hero
        text, stats = lede + [f"Sample code: {sampled} of {lectures} lectures"], ""

    main = f"""<div class="home">
  <header class="hero{" hero--stats" if stats else ""}">
    <div class="hero-main">
      <p class="eyebrow">{E(eyebrow)}</p>
      <h1>{E(heading)}</h1>
      <p class="lede">{"<br>".join(E(ln) for ln in text)}</p>
      <div class="hero-actions">
        <a class="btn primary" href="pages/{pages[0]["slug"]}.html">Start at {E(pages[0]["serial"])}</a>
        <a class="btn" href="data/index.json">View JSON index</a>
      </div>
    </div>
    {stats}
  </header>
  {"".join(cards)}
</div>"""

    return SHELL.format(
        title="CCAF — Course Content Guide",
        desc=f"All {len(pages)} pages of the CCA-F course content guide: {lectures} lectures by domain and module.",
        root="",
        ver=ver,
        count=len(pages),
        ai_toggle="",
        nav=nav,
        main=main,
        aside=AI_PANEL,
        data="",
    )


def main() -> int:
    guide, pages, report = collect()
    anchors = guide["anchors"]
    config = ai_config(load_env())
    ver = asset_version()

    for sub in ("pages", "data"):
        shutil.rmtree(SITE / sub, ignore_errors=True)
    (SITE / "pages").mkdir(parents=True, exist_ok=True)
    (SITE / "data" / "pages").mkdir(parents=True, exist_ok=True)

    index_payload = [
        {
            "index": p["index"], "serial": p["serial"], "title": p["title"],
            "group": p["group"], "slug": p["slug"], "meta": p["meta"], "source": p["source"],
            "lectures": p["lectures"], "samples": p["sampled"], "blocks": len(p["blocks"]),
            "href": f'pages/{p["slug"]}.html',
            "data": f'data/pages/{p["slug"]}.json',
        }
        for p in pages
    ]
    (SITE / "data" / "index.json").write_text(
        json.dumps(index_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    for p in pages:
        (SITE / "data" / "pages" / f'{p["slug"]}.json').write_text(
            json.dumps({k: p[k] for k in PAYLOAD_KEYS}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    for p in pages:
        nav = render_nav(pages, current=p["slug"])
        (SITE / "pages" / f'{p["slug"]}.html').write_text(
            page_html(p, pages, nav, anchors, config, ver), encoding="utf-8"
        )
    (SITE / "index.html").write_text(
        index_html(guide, pages, render_nav(pages, None), ver), encoding="utf-8"
    )

    blocks = sum(len(p["blocks"]) for p in pages)
    kinds: dict[str, int] = {}
    for p in pages:
        for b in p["blocks"]:
            kinds[b["kind"]] = kinds.get(b["kind"], 0) + 1
    lectures = sum(p["lectures"] for p in pages)
    sampled = sum(p["sampled"] for p in pages)
    found, stray = find_samples()
    refs = {b["ref"].upper() for p in pages for b in p["blocks"] if b["kind"] == "lecture"}
    print(f"pages: {len(pages)}")
    print(f"lectures: {lectures}")
    print(f"blocks: {blocks}  {kinds}")
    print(f"samples: {sampled} of {lectures} lectures")
    print(f"explainers: {len(report['explained'])} of {sampled} sampled lectures")
    if report["missing"]:
        print(textwrap.fill(
            "no Problem/Solution/Flow header yet: " + ", ".join(report["missing"]),
            width=100, initial_indent="  ", subsequent_indent="    ",
        ))
    for w in report["warnings"]:
        print(f"WARNING: {w}")
    for f in stray:
        print(f"WARNING: {f.relative_to(HERE).as_posix()} does not start with a lecture ref - skipped")
    for ref in sorted(set(found) - refs):
        for f in found[ref]:
            print(f"WARNING: {f.relative_to(HERE).as_posix()} - no lecture {ref} in {DOC} - skipped")
    print(f"assets: v{ver}")
    print(f"output: {SITE}")
    if config:
        print(
            f"WARNING: {config['provider']} key from .env baked into {len(pages)} pages "
            "- keep site/ private"
        )
    else:
        print("no .env key found - the AI panel will ask for one in the browser")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
