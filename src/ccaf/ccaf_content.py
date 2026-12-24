"""Hand-written teaching content that sits beside the workbooks.

The workbooks stay the only source of the study text. This module loads the
extra layers kept in `content/` and attaches them to parsed pages:

- `content/annotations/<slug>.json`: an explanation for every code block and
  its lines. Each entry is keyed by a hash of the block's lines, so a later
  workbook edit marks the entry stale instead of attaching it to the wrong code.
- `content/workflows.json`: one explainer per page (problem, how it's solved,
  and a flow of numbered steps in lanes), plus the `pipeline` explainer shown on
  the index page. A note whose text starts `Step n:` marks where step n
  happens in the code; the flow links to it.
- `content/journeys.json`: the site-wide workflows shown after the practice
  assessments. A flow whose steps link to the pages that teach them, and
  decision cards (a question, when to use each option, the common trap).

Both the site and the PDF builder use these helpers.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from ccaf_parse import BOX_DRAWING, comment_spans

HERE = Path(__file__).parent
CONTENT = HERE / "content"  # hand-written teaching content, committed with the workbooks

# A line made only of brackets, quotes and punctuation (`});`, `"""`, `---`).
TRIVIAL = re.compile(r"""^[\s()\[\]{},;:'"`\-=_*#/<>|.!?+~^&%$@\\]*$""")

# A note that marks where a flow step happens: "Step 3: …" or "Steps 3-4: …".
STEP_MARK = re.compile(r"^Steps? (\d+)(?:\s*[–-]\s*(\d+))?:\s")

# Flow limits, as in CCAF-2: short steps in at most 4 lanes of 2-6 steps.
MAX_LANES, MAX_STEPS, MAX_STEP_CHARS, MAX_LABEL = 4, 6, 42, 24
# Decision cards on the site-wide workflows (content/journeys.json): one short
# question, 2-4 options that fit side by side, and one line for the trap.
MAX_QUESTION, MAX_OPTIONS, MAX_OPTION_NAME, MAX_WHEN, MAX_TRAP = 70, 4, 28, 110, 140
# Decision trees: each check, and each answer's code example.
MAX_ASK, MAX_CODE_LINES, MAX_CODE_WIDTH = 90, 8, 64
CODE_LANGS = ("python", "json", "yaml", "bash", "markdown", "text")

# Code strip labels. A first line naming a file ("# tools/agent.py",
# "// File: src/a.ts (AFTER)") gives the name and, from its extension, the
# language. Otherwise only certain cases get a language: text that parses as
# JSON, and Python with unmistakable syntax and no Markdown mixed in.
FILE_LINE = re.compile(
    r"^\s*(?:#|//)\s*(?:(?i:file):\s*)?`?((?:~/|\.?/)?(?:[\w.@-]+/)*[\w-][\w.-]*\.([A-Za-z]\w*))`?"
    r"(?:\s*\(.*\))?\s*$"
)
EXT_LANG = {
    "py": "Python", "js": "JavaScript", "mjs": "JavaScript", "ts": "TypeScript",
    "tsx": "TypeScript", "json": "JSON", "yml": "YAML", "yaml": "YAML",
    "md": "Markdown", "toml": "TOML", "sh": "Shell",
}
PY_STRONG = re.compile(
    r"^\s*(def |class \w+[:(]|async def |import \w|from [\w.]+ import |elif )|\bself\."
)
JS_HINT = re.compile(r"^\s*(const |let |function |export |import .* from ['\"])|=>|\bfunction\b")
MIXED = re.compile(r"^(#{2,6} \S|\*\*|```|---\s*$|\|.*\|\s*$|paths:|on:\s*$|jobs:\s*$)")


def slugify(serial: str) -> str:
    """`Task 1.1` -> `task-1-1`, `Scenario 3` -> `scenario-3`."""
    return re.sub(r"[^a-z0-9]+", "-", serial.lower()).strip("-")


def block_hash(lines: list[str]) -> str:
    """Identity of a code block: the first 12 hex digits of sha1 over its lines."""
    return hashlib.sha1("\n".join(lines).encode("utf-8")).hexdigest()[:12]


def needs_note(segs: list[tuple[str, bool]]) -> bool:
    """Whether a code line (as comment_spans segments) must be explained.

    Blank lines, lines that are already comments, bracket/punctuation-only
    lines and box-drawing diagram lines explain themselves.
    """
    text = "".join(t for t, _ in segs)
    if not text.strip() or BOX_DRAWING.search(text) or TRIVIAL.match(text):
        return False
    return not all(is_comment or not t.strip() for t, is_comment in segs)


def comment_marker(lines: list[str]) -> str:
    """The comment syntax explanations use inside this block: `//` or `#`."""
    joined = "\n".join(lines)
    # JavaScript / TypeScript: // comments, arrows, const/let/function/export.
    if re.search(r"^\s*//|=>|^\s*(const|let|function|export)\b", joined, re.M):
        return "//"
    # JSON-like data (a line opening with a bracket) that isn't Python.
    if re.search(r"^\s*[\[{]", joined, re.M) and not re.search(r"^\s*(def|import|from)\b", joined, re.M):
        return "//"
    return "#"  # Python, YAML, shell, markdown and plain text


def code_label(lines: list[str]) -> tuple[str | None, str | None]:
    """(file name, language) for a code block's strip; either may be None.

    Deliberately conservative: a wrong label is worse than none.
    """
    m = FILE_LINE.match(lines[0]) if lines else None
    if m:
        return m.group(1), EXT_LANG.get(m.group(2).lower())
    if any(MIXED.match(ln) or BOX_DRAWING.search(ln) for ln in lines):
        return None, None
    text = "\n".join(lines)
    if text.lstrip()[:1] in "{[":
        try:
            json.loads(text)
            return None, "JSON"
        except ValueError:
            pass
    if any(PY_STRONG.search(ln) for ln in lines) and not any(JS_HINT.search(ln) for ln in lines):
        return None, "Python"
    return None, None


def note_steps(text: str) -> list[int]:
    """The flow steps a note marks ("Step 3: …" -> [3], "Steps 3-5: …" -> [3, 4, 5])."""
    m = STEP_MARK.match(text)
    if not m:
        return []
    a = int(m.group(1))
    z = int(m.group(2) or a)
    return list(range(a, z + 1)) if a <= z else []


def load_annotations(slug: str) -> dict[str, dict]:
    """Annotation entries for one page, keyed by block hash (empty if none)."""
    f = CONTENT / "annotations" / f"{slug}.json"
    if not f.exists():
        return {}
    data = json.loads(f.read_text(encoding="utf-8"))
    return {b["hash"]: b for b in data.get("blocks", [])}


def attach_notes(slug: str, blocks: list[dict], stats: dict) -> None:
    """Add `notes` to each code block dict that has a matching annotation entry.

    `notes` is {"summary", "marker", "items": [{"from", "to", "text"}]} with
    1-based inclusive line ranges. Updates `stats` with coverage counters:
    blocks, annotated, stale (entries whose hash matches no block), uncovered
    (lines that need a note but have none) and bad (out-of-range notes).
    """
    entries = load_annotations(slug)
    used: set[str] = set()  # entry hashes that found their block
    for b in blocks:
        if b["kind"] != "code":
            continue
        stats["blocks"] = stats.get("blocks", 0) + 1
        h = block_hash(b["lines"])
        entry = entries.get(h)
        if entry is None:
            # New or edited code: no explanation yet (or its entry is now stale).
            stats.setdefault("missing", []).append(f"{slug}#{h}")
            continue
        used.add(h)
        n = len(b["lines"])
        items = []
        for note in entry.get("notes", []):
            lo, hi = int(note["from"]), int(note.get("to", note["from"]))
            # Drop (and count) notes pointing outside the block or with no text.
            if not (1 <= lo <= hi <= n) or not str(note.get("text", "")).strip():
                stats["bad"] = stats.get("bad", 0) + 1
                continue
            items.append({"from": lo, "to": hi, "text": note["text"].strip()})
        items.sort(key=lambda x: (x["from"], x["to"]))  # render top to bottom
        # Every line that needs explaining should fall inside some note's range.
        covered = {ln for it in items for ln in range(it["from"], it["to"] + 1)}
        for i, segs in enumerate(comment_spans(b["lines"]), 1):
            if needs_note(segs) and i not in covered:
                stats["uncovered"] = stats.get("uncovered", 0) + 1
        b["notes"] = {
            "summary": str(entry.get("summary", "")).strip(),
            "marker": comment_marker(b["lines"]),
            "items": items,
        }
        stats["annotated"] = stats.get("annotated", 0) + 1
    # Entries whose code no longer exists on the page: the workbook changed
    # after they were written, so they need re-annotating.
    stale = [h for h in entries if h not in used]
    if stale:
        stats.setdefault("stale", []).extend(f"{slug}#{h}" for h in stale)


def _number_lanes(raw_lanes: list[dict]) -> tuple[list[dict], int]:
    """Lanes with their steps numbered 1..N in reading order, and N.

    A step is a string, or {text, to} where `to` is the slug of the page that
    teaches it (the site-wide workflows); `to` is kept only when given.
    """
    n = 0
    lanes = []
    for lane in raw_lanes:
        steps = []
        for step in lane.get("steps", []):
            n += 1
            if isinstance(step, dict):
                item = {"n": n, "text": str(step.get("text", "")).strip()}
                if step.get("to"):
                    item["to"] = str(step["to"]).strip()
            else:
                item = {"n": n, "text": str(step).strip()}
            steps.append(item)
        lanes.append({"label": str(lane.get("label", "")).strip(),
                      "loop": bool(lane.get("loop")), "steps": steps})
    return lanes, n


def load_workflows() -> dict[str, dict]:
    """All explainer specs from content/workflows.json, keyed by id (empty if none).

    Each spec is {title, pages, problem, solution, lanes: [{label?, steps: [str],
    loop?}]}. The returned specs carry `lanes` with numbered steps:
    [{label, loop, steps: [{n, text}]}], numbered 1..N across lanes in reading order.
    """
    f = CONTENT / "workflows.json"
    if not f.exists():
        return {}
    raw = json.loads(f.read_text(encoding="utf-8")).get("workflows", {})
    out: dict[str, dict] = {}
    for wid, w in raw.items():
        lanes, n = _number_lanes(w.get("lanes", []))
        out[wid] = {**w, "lanes": lanes, "step_count": n}
    return out


def workflow_warnings(workflows: dict[str, dict]) -> list[str]:
    """Shape problems worth fixing in content/workflows.json (the build prints them)."""
    warnings: list[str] = []
    for wid, w in workflows.items():
        for key in ("title", "problem", "solution"):
            if not str(w.get(key, "")).strip():
                warnings.append(f"{wid}: no {key}")
        lanes = w["lanes"]
        if not 1 <= len(lanes) <= MAX_LANES:
            warnings.append(f"{wid}: {len(lanes)} lanes (keep it to 1-{MAX_LANES})")
        if len(lanes) > 1 and not all(lane["label"] for lane in lanes):
            warnings.append(f"{wid}: several lanes, so every lane needs a label")
        for lane in lanes:
            if len(lane["label"]) > MAX_LABEL or ":" in lane["label"]:
                warnings.append(f"{wid}: lane label {lane['label']!r} (<= {MAX_LABEL} chars, no colon)")
            if not 1 <= len(lane["steps"]) <= MAX_STEPS:
                warnings.append(f"{wid}: a lane has {len(lane['steps'])} steps (keep it to {MAX_STEPS})")
            for s in lane["steps"]:
                if not s["text"] or len(s["text"]) > MAX_STEP_CHARS:
                    warnings.append(f"{wid}: step {s['n']} is empty or over {MAX_STEP_CHARS} chars")
    return warnings


def workflows_for(slug: str, workflows: dict[str, dict]) -> list[dict]:
    """The explainer specs that list `slug` in their `pages`, each with its `id`."""
    return [{"id": k, **w} for k, w in workflows.items() if slug in w.get("pages", [])]


# ------------------------------------------------------- site-wide workflows
#
# content/journeys.json holds the workflows that span the whole site (the
# "Workflows" nav group). A journey is one page: a flow like an explainer's,
# except that every step names the page that teaches it, plus decision cards.
# "Journey" is only the internal name, to keep them apart from the per-page
# explainers above, which the code has always called workflows.

def load_journeys() -> tuple[list[dict], dict[str, dict]]:
    """The journeys in page order and the decision cards by id (empty if none).

    A journey comes back as {n, slug, title, summary, problem, solution,
    scenarios, lanes (numbered, as load_workflows gives them), step_count,
    choices: [ids]}; `"choices": "all"` becomes every card, by domain. A card
    is {id, domain, question, options: [{name, when, to}], trap, note}.
    """
    f = CONTENT / "journeys.json"
    if not f.exists():
        return [], {}
    raw = json.loads(f.read_text(encoding="utf-8"))
    choices: dict[str, dict] = {}
    for cid, c in raw.get("choices", {}).items():
        # A card is a yes/no ladder: `steps` are checks asked in order (the first
        # Yes wins) and `otherwise` is the answer when every check says No. Both
        # become `options`, so links and coverage treat every answer alike; an
        # option's `ask` is its check ("" for the fallback).
        raw_opts = c.get("options") or (list(c.get("steps", [])) + ([c["otherwise"]] if c.get("otherwise") else []))
        choices[cid] = {
            "id": cid, "domain": int(c.get("domain", 0)),
            "question": str(c.get("question", "")).strip(),
            # `to` may name a step ("task-1-5#step-3"): `to` keeps the page, `at` the step.
            "options": [{"name": str(o.get("name", "")).strip(), "when": str(o.get("when", "")).strip(),
                         "to": str(o.get("to", "")).strip().partition("#")[0],
                         "at": str(o.get("to", "")).strip().partition("#")[2], "ask": str(o.get("ask", "")).strip(),
                         "code": [str(x) for x in o.get("code", [])], "lang": str(o.get("lang", "")).strip()}
                        for o in raw_opts],
            "tree": "steps" in c,
            "trap": str(c.get("trap", "")).strip(), "note": str(c.get("note", "")).strip(),
        }
    # "all" keeps the file's order within each domain, so related cards stay together.
    every = sorted(choices, key=lambda cid: choices[cid]["domain"])
    journeys = []
    for j in sorted(raw.get("journeys", []), key=lambda j: j.get("n", 0)):
        lanes, n = _number_lanes(j.get("lanes", []))
        picked = j.get("choices", [])
        journeys.append({
            "n": int(j["n"]), "slug": f'workflow-{j["n"]}',
            "title": str(j.get("title", "")).strip(), "summary": str(j.get("summary", "")).strip(),
            "problem": str(j.get("problem", "")).strip(), "solution": str(j.get("solution", "")).strip(),
            "scenarios": list(j.get("scenarios", [])), "lanes": lanes, "step_count": n,
            "all_choices": picked == "all",
            "choices": list(every) if picked == "all" else list(picked),
        })
    return journeys, choices


def load_concepts() -> dict:
    """The exam layer in content/concepts.json: per task, one concept for each of
    the exam guide's Knowledge (k) and Skills (s) items, the anti-patterns with
    why each fails and the fix, the exact names to memorise, and (`versus`) where
    the exam's answer differs from Claude Code today; per domain, a
    summary and the last-hour review lines. `guide` holds only how many k and s
    items each task has (never the guide's text), so the build can prove that
    every item has a concept. Empty dict when the file is missing.
    """
    f = CONTENT / "concepts.json"
    if not f.exists():
        return {}
    raw = json.loads(f.read_text(encoding="utf-8"))
    tasks = {}
    for slug, t in raw.get("tasks", {}).items():
        tasks[slug] = {
            "concepts": [{"ref": str(c["ref"]), "text": str(c["text"]).strip(), "to": str(c["to"]).strip()}
                         for c in t.get("concepts", [])],
            "antipatterns": [{k: str(a[k]).strip() for k in ("mistake", "why", "fix", "to")}
                             for a in t.get("antipatterns", [])],
            "exact": [{"name": str(e["name"]).strip(), "note": str(e["note"]).strip()} for e in t.get("exact", [])],
            "versus": [{k: str(v[k]).strip() for k in ("exam", "today", "to")} for v in t.get("versus", [])],
        }
    domains = {int(d): {"summary": str(v.get("summary", "")).strip(),
                        "lastHour": [str(x).strip() for x in v.get("lastHour", [])]}
               for d, v in raw.get("domains", {}).items()}
    return {"guide": {k: list(v) for k, v in raw.get("guide", {}).items()}, "domains": domains, "tasks": tasks}


def concept_warnings(concepts: dict, slugs: set[str]) -> tuple[list[str], dict]:
    """Problems in content/concepts.json, and the counts the build prints.

    Every guide item (`guide`: {"1.1": [k, s]}) needs exactly one concept with
    its ref ("1.1.k2"), every task at least two anti-patterns, and every link a
    real page or live project (`#step-n` anchors are checked by the build once pages render).
    """
    warnings: list[str] = []
    stats = {"tasks": 0, "items": 0, "covered": 0, "k": 0, "s": 0, "antipatterns": 0, "exact": 0}
    if not concepts:
        return warnings, stats
    for task, (nk, ns) in sorted(concepts["guide"].items()):
        slug = "task-" + task.replace(".", "-")
        t = concepts["tasks"].get(slug)
        stats["items"] += nk + ns
        if not t:
            warnings.append(f"{slug}: no concepts")
            continue
        stats["tasks"] += 1
        want = [f"{task}.k{i}" for i in range(1, nk + 1)] + [f"{task}.s{i}" for i in range(1, ns + 1)]
        refs = [c["ref"] for c in t["concepts"]]
        for r in want:
            n = refs.count(r)
            if n == 1:
                stats["covered"] += 1
                stats[r.split(".")[2][0]] += 1
            else:
                warnings.append(f"{slug}: guide item {r} has {n} concepts (want 1)")
        for r in sorted(set(refs) - set(want)):
            warnings.append(f"{slug}: unknown guide item {r}")
        if len(t["antipatterns"]) < 2:
            warnings.append(f"{slug}: {len(t['antipatterns'])} anti-patterns (want at least 2)")
        stats["antipatterns"] += len(t["antipatterns"])
        stats["exact"] += len(t["exact"])
        for kind, items in (("concept", t["concepts"]), ("anti-pattern", t["antipatterns"])):
            for x in items:
                if x["to"].split("#")[0] not in slugs:
                    warnings.append(f"{slug}: {kind} links to unknown page {x['to']!r}")
        for a in t["antipatterns"]:
            if not all(a[k] for k in ("mistake", "why", "fix")):
                warnings.append(f"{slug}: an anti-pattern is missing its mistake, why or fix")
    for slug in sorted(set(concepts["tasks"]) - {"task-" + t.replace(".", "-") for t in concepts["guide"]}):
        warnings.append(f"{slug}: not a task in `guide`")
    for d in DOMAINS:
        v = concepts["domains"].get(d)
        if not v or not v["summary"] or not 6 <= len(v["lastHour"]) <= 8:
            warnings.append(f"domain {d}: needs a summary and 6-8 last-hour lines")
    return warnings, stats


def journey_warnings(journeys: list[dict], choices: dict[str, dict], slugs: set[str]) -> list[str]:
    """Shape and coverage problems in content/journeys.json (the build prints them).

    `slugs` are the content pages. Every one of them must be linked from a
    step, an option or a journey's `scenarios`, so the workflows really do
    cover the whole site.
    """
    warnings: list[str] = []
    linked: set[str] = set()
    used: set[str] = set()
    for j in journeys:
        wid = j["slug"]
        for key in ("title", "summary"):
            if not j[key]:
                warnings.append(f"{wid}: no {key}")
        if j["lanes"]:
            # The flow obeys the explainers' limits (lanes, steps, lengths, labels).
            warnings.extend(workflow_warnings({wid: j}))
            for lane in j["lanes"]:
                for s in lane["steps"]:
                    if not s.get("to"):
                        warnings.append(f"{wid}: step {s['n']} links to no page")
                    elif s["to"] not in slugs:
                        warnings.append(f"{wid}: step {s['n']} links to unknown page {s['to']!r}")
                    else:
                        linked.add(s["to"])
        for slug in j["scenarios"]:
            if slug not in slugs:
                warnings.append(f"{wid}: unknown scenario page {slug!r}")
            linked.add(slug)
        if len(set(j["choices"])) != len(j["choices"]):
            warnings.append(f"{wid}: a decision is listed twice")
        for cid in j["choices"]:
            if cid not in choices:
                warnings.append(f"{wid}: unknown decision {cid!r}")
            elif not j["all_choices"]:
                used.add(cid)
    for cid, c in choices.items():
        if c["domain"] not in DOMAINS:
            warnings.append(f"{cid}: domain {c['domain']} is not 1-5")
        if not c["question"] or len(c["question"]) > MAX_QUESTION or not c["question"].endswith("?"):
            warnings.append(f"{cid}: the question must end with ? and stay within {MAX_QUESTION} chars")
        if not 2 <= len(c["options"]) <= MAX_OPTIONS:
            warnings.append(f"{cid}: {len(c['options'])} options (keep it to 2-{MAX_OPTIONS})")
        for k, o in enumerate(c["options"]):
            last = k == len(c["options"]) - 1
            if c["tree"] and (o["ask"] or not last) and (not o["ask"].endswith("?") or len(o["ask"]) > MAX_ASK):
                warnings.append(f"{cid}: check {k + 1} must end with ? and stay within {MAX_ASK} chars")
            if c["tree"] and not 2 <= len(o["code"]) <= MAX_CODE_LINES:
                warnings.append(f"{cid}: option {o['name']!r} needs 2-{MAX_CODE_LINES} lines of code")
            if any(len(x) > MAX_CODE_WIDTH for x in o["code"]):
                warnings.append(f"{cid}: option {o['name']!r} has a code line over {MAX_CODE_WIDTH} chars")
            if o["code"] and o["lang"] not in CODE_LANGS:
                warnings.append(f"{cid}: option {o['name']!r} has lang {o['lang']!r}")
            if not o["name"] or len(o["name"]) > MAX_OPTION_NAME:
                warnings.append(f"{cid}: option {o['name']!r} is empty or over {MAX_OPTION_NAME} chars")
            if not o["when"] or len(o["when"]) > MAX_WHEN:
                warnings.append(f"{cid}: option {o['name']!r} needs a `when` of at most {MAX_WHEN} chars")
            if o["to"] not in slugs:
                warnings.append(f"{cid}: option {o['name']!r} links to unknown page {o['to']!r}")
            else:
                linked.add(o["to"])
        if not c["trap"] or len(c["trap"]) > MAX_TRAP:
            warnings.append(f"{cid}: needs a trap of at most {MAX_TRAP} chars")
        if cid not in used:
            warnings.append(f"{cid}: no workflow's own list uses this decision")
    for slug in sorted(slugs - linked):
        warnings.append(f"{slug}: no workflow step or decision links to this page")
    return warnings


# ------------------------------------------------------------ MCQ detection
#
# The site turns every multiple-choice question into an interactive card. The
# blocks are not changed (the JSON, the PDFs and the AI context still see the
# text); find_mcqs only says which blocks a card replaces. The anchor is the
# answer marker, because question headings come in many forms but the options
# always sit right before "Correct Answer: X".

# "Correct Answer: B", "CORRECT ANSWER: B", "ANSWER: B ✓", "✓ Correct Answer: B",
# "**Correct Answer: B**", "### **Correct Answer: B**", "Correct Answer: C (with B …)",
# and for a multiple-response item "Correct Answers: B, D" / "Correct Answers: B and D".
# Letters after the first must be capitals, so "B, a hook …" stays one answer.
MCQ_ANSWER = re.compile(
    r"^\W*(?:correct\s+answers?|answers?)\s*:\s*\**\s*"
    r"([A-E](?:\s*(?:,|&|\band\b)\s*(?-i:[A-E])\b)*)\b(.*)$",
    re.I,
)
# How many responses a multiple-response item asks for: "(Select 2.)", "Select two", "Choose 2".
MCQ_SELECT = re.compile(r"\b(?:select|choose)\s+(\d|two|three|four)\b", re.I)
# The same clause at the end of a question line ("Which two …? (Select 2.)").
MCQ_SELECT_TAIL = re.compile(r"\s*\(?\s*(?:select|choose)\s+(?:\d|two|three|four)\b[^)]*\)?[.\s]*$", re.I)
NUMBER_WORDS = {"two": 2, "three": 3, "four": 4}
# "A) text" in prose, "**A)** text" inside a code block.
MCQ_OPTION = re.compile(r"^\s*(?:\*\*)?([A-E])\)(?:\*\*)?\s+(.+?)\s*$")
# task-1-4 style: each option is followed by its own verdict line.
MCQ_VERDICT = re.compile(r"^\s*([✓✔✗✘])\s*(?:(?:CORRECT|Correct|WRONG|Wrong|INCORRECT|Incorrect)\b[.:!]?)?\s*(.*)$")
# The heading of an MCQ swallowed into a code block ("## MCQ 1.4: …", "### **MCQ Question 4**").
MCQ_CODE_HEAD = re.compile(r"^#{1,6}\s*(?:\*\*)?\s*(?:MCQ\b|Question\b)")
MCQ_CODE_QLABEL = re.compile(r"^\s*\*\*Question:?\*\*:?\s*")
MCQ_STEM_LABEL = re.compile(r"^\s*(?:MCQ\s+)?Question\s*:?\s*", re.I)

# The line that opens an MCQ: "MCQ 1: Title", "QUESTION 2:", "Question 1.1.1: Title",
# "MCQ Question 2.1", "Question:", "MCQ Case Study 3: Title".
MCQ_MARKER = re.compile(r"^\W*(?:MCQ\b|QUESTION\b|Question\b|(?:MCQ\s+)?Case\s+Study\b)", re.I)
# A numbered case-study heading is a page section ("On this page" level 1, as
# build_site's TOC_SECTION): it stays outside the card.
MCQ_SECTION = re.compile(r"^\W*(?:MCQ\s+)?Case\s+Study\s*#?\s*\d", re.I)
# The numbering in front of a marker's title: "MCQ 1:", "Question 1.1.1:", "MCQ Case Study #2:", "Question 1A:".
MCQ_TITLE_PREFIX = re.compile(
    r"^(?:MCQ\s*)?(?:Case\s+Study\s*)?(?:Question\s*)?#?\s*"
    r"(?:\d+(?:\.\d+)*(?-i:[A-Z](?![a-z]))?)?\s*[:.\-–—]?\s*",
    re.I,
)
# Where an MCQ's explanation stops: the implementation walkthrough, the next
# question or case study, a rule. "Key Principle:" is the explanation's last line.
MCQ_EXPL_END = re.compile(
    r"^\W*(?:Developer\b|Implementation\b|Code\s+Solution|Before\s*(?:[:&/(→]|State\b)|"
    r"(?-i:BEFORE)\b|Hands-On|Why\s+this\s+matters|Distractor\s+Analysis|Step\s+\d|C-C-E-R|Results\b|"
    r"(?:MCQ\s+)?Case\s+Study|MCQ\b|QUESTION\b|Question\b|Scenario\b|"
    # captions of the code or table that follows: "File: x.py", "Code Example: …", "Summary Table: …"
    r"File\s*:|File\s+Structure|Code\s+(?:Example|Implementation|Solution)|Summary\s+Table|Quick\s+Reference|"
    r"Solution\s*(?::|Implementation)|Example\s*:|Fix\s*:|Test\s+Case\b|Structured\s+\w+\s+(?:Response\s+)?Format\b)",
    re.I,
)
# Walking back from the options, these mean the previous material (an
# implementation walkthrough) has been reached: no title marker above.
MCQ_BACK_STOP = re.compile(
    r"^\W*(?:Developer\b|Implementation\b|Code\s+Solution|Before\s*(?:[:&/(→]|State\b)|(?-i:BEFORE)\b|"
    r"Hands-On|Why\s+this\s+matters|Distractor\s+Analysis|Step\s+\d|C-C-E-R|Results\b|Key\s+Principle)",
    re.I,
)
MCQ_KEY = re.compile(r"^\W*Key\s+(?:Principle|Takeaway|Insight)s?\b", re.I)
# Labels the card's own panels replace ("Inline Explanation:", "Explanation (Plain English):",
# "Why others fail:", "Options:").
MCQ_LABEL = re.compile(
    r"^\W*(?:(?:Inline\s+)?(?:Explanations?|Reasoning|Calculation)(?:\s*\([^)]*\))?(?:\s+for\s+all\s+options)?|"
    r"Why\s+(?:the\s+)?(?:others?|wrong|incorrect)(?:\s+(?:options?|answers?))?\s+(?:fail|are\s+wrong)|Options)\s*:?[\s*]*$",
    re.I,
)
# A reason that belongs to one option: "Why A fails: …", "Why C is over-engineered: …",
# "A (Incorrect): …", "A) Incorrect — …", "Option A fails because …", "B is correct …", "A: …".
MCQ_REASON = [
    re.compile(r"^\W*(?i:why)\s+(?i:option\s+)?([A-E])\b[^:]{0,40}:"),
    re.compile(
        r"^\W*(?i:option\s+)?([A-E])(?:\)|:|\s*\((?i:in)?(?i:correct)[^)]*\)|"
        r"\s+(?i:is\s+)?(?i:correct|wrong|incorrect|fails?|works|succeeds)\b|"
        r"\s*[-–—]\s*(?i:correct|wrong|incorrect)\b)"  # "A - Wrong: …"
    ),
    re.compile(r"^\W*(?i:option\s+)?([A-E])\s*\([^)]{1,60}\)\s*:"),  # "B (scale instances): …"
    re.compile(r"^\W*(?i:option)\s+([A-E])\b"),  # "Option A wastes quota …"
]
# A line naming two options ("Option A adds latency … Option C shifts …") is general text.
MCQ_OPTION_REF = re.compile(r"\bOption\s+([A-E])\b", re.I)
MCQ_LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s")  # "- item", "1. item": a list under a reason label
# Explanation lines that stay in the Why panel rather than under an option.
MCQ_WHY_EXTRA = re.compile(
    r"^\W*(?:Key\s+(?:Principle|Takeaway|Insight)s?|Production\s+(?:Impact|Reality|Note|Lesson)s?|"
    r"Real[- ]World|Exam\s+(?:Tip|Trap|Note)s?|Bottom\s+Line|Takeaway|Common\s+(?:Mistake|Pitfall|Trap)s?|"
    r"Domain\s+(?:Connection|Mapping)|Remember\b|Impact\s*:|Trade-?offs?\s*:)",
    re.I,
)
# An unnumbered "Question: …" line is question text, not a title marker: keep
# walking back for "MCQ 3: Title" above it.
MCQ_QLABEL = re.compile(r"^\W*Question\s*:", re.I)

# The case-study setup before a question ("Scenario: …", "Scenario Context",
# "SCENARIO:", "Realistic Scenario", "Problem Statement") becomes the card's
# Scenario panel. A section is "Case Study N" or "Scenario A:" (build_site's TOC_SECTION).
SETUP_SECTION = re.compile(r"^\W*(?:(?:MCQ\s+)?Case\s+Study\s*#?\s*\d|Scenario\s+[A-Z]\s*:)", re.I)
_SETUP_HEAD = (r"^\W*(?:(?:Realistic|Production)\s+)?(?:Scenario|Context|Problem\s+Statement)"
               r"(?:\s+(?:Context|Setup|Background))?\s*")
SETUP_START = re.compile(_SETUP_HEAD + r"(?::|$)", re.I)
SETUP_LABEL = re.compile(_SETUP_HEAD + r":?\s*$", re.I)  # the whole line is the label
SETUP_PREFIX = re.compile(_SETUP_HEAD + r":\s+", re.I)  # "Scenario: Your team …" -> "Your team …"
# Material that isn't a question's setup: a worked answer, a reference table, an implementation.
SETUP_STOP = re.compile(
    r"^\W*(?:Answer\s*:|Best\s+Practice|Quick\s+Reference|Summary\s+Table|File\s*:|File\s+Structure|"
    r"Code\s+(?:Example|Implementation|Solution)|Solution\s*(?::|Implementation))",
    re.I,
)


def _letters_ok(options: list[dict]) -> bool:
    """Options run A, B, C, … with no gaps (at least two of them)."""
    return len(options) >= 2 and [o["letter"] for o in options] == list("ABCDE"[: len(options)])


def _answer(b: dict) -> tuple[list[str], str] | None:
    """([letters], hedge) when block `b` is a one-line answer marker. One
    letter for a multiple-choice item, several for a multiple-response one."""
    if len(b["lines"]) != 1 or b["kind"] not in ("heading", "prose", "code"):
        return None
    m = MCQ_ANSWER.match(b["lines"][0])
    if not m:
        return None
    hedge = m.group(2).replace("**", "").replace("✓", "").strip(" .:-—")
    return re.findall(r"[A-E]", m.group(1).upper()), hedge


def mcq_select(m: dict) -> int | None:
    """The number of responses the question says to select ("Select 2"), from
    its text or its title; None when it doesn't say."""
    for ln in [*m["stem"], m["title"]]:
        hit = MCQ_SELECT.search(ln)
        if hit:
            word = hit.group(1).lower()
            return int(word) if word.isdigit() else NUMBER_WORDS[word]
    return None


def _stem(blocks: list[dict], i: int) -> tuple[int, list[str]] | None:
    """The question text just before the options at block i, if it is a prose
    block that asks it (ends with "?" or starts with a "Question:" label).
    Returns (block index, lines) with the label stripped. Headings never count:
    they stay in the page so the "On this page" index keeps them."""
    j = i - 1
    if j >= 0 and blocks[j]["kind"] == "prose" and [ln.strip() for ln in blocks[j]["lines"]] == ["Options:"]:
        j -= 1  # an "Options:" label between the question and the options
    if j < 0 or blocks[j]["kind"] != "prose" or len(blocks[j]["lines"]) > 4:
        return None
    lines = blocks[j]["lines"]
    if MCQ_OPTION.match(lines[0]) or MCQ_ANSWER.match(lines[0]):
        return None
    labelled = bool(re.match(r"^\s*Question\s*:", lines[0], re.I))
    last = MCQ_SELECT_TAIL.sub("", lines[-1]).rstrip()  # "Which two …? (Select 2.)"
    # "…?" or a lead-in sentence such as "Your strategy should prioritize:".
    asks = last.endswith("?") or (last.endswith(":") and len(last.split()) >= 4)
    if not (asks or labelled):
        return None
    out = [MCQ_STEM_LABEL.sub("", lines[0], count=1) if labelled else lines[0], *lines[1:]]
    out = [ln for ln in out if ln.strip()]
    return (j, out) if out else None


def _code_mcq(lines: list[str]) -> dict | None:
    """An MCQ at the tail of a code block: (cut, title, stem lines, options).
    `cut` is the 0-based index of the first line the card replaces."""
    k = len(lines) - 1
    while k >= 0 and (not lines[k].strip() or lines[k].strip() == "---"):
        k -= 1  # trailing blank lines and a closing rule
    opts: list[dict] = []
    while k >= 0 and (not lines[k].strip() or MCQ_OPTION.match(lines[k])):
        m = MCQ_OPTION.match(lines[k])
        if m:
            opts.insert(0, {"letter": m.group(1), "text": m.group(2), "why": ""})
        k -= 1
    if not _letters_ok(opts):
        return None
    first_opt = k + 1
    # Walk up to the "## MCQ …" heading line, at most 15 lines, never past a rule.
    head = None
    for j in range(k, max(-1, k - 15), -1):
        s = lines[j].strip()
        if s == "---":
            break
        if MCQ_CODE_HEAD.match(s):
            head = j
            break
    if head is None:
        return {"cut": first_opt, "title": "", "stem": [], "options": opts}
    title = re.sub(r"^#+\s*", "", lines[head]).replace("**", "").strip()
    stem = [MCQ_CODE_QLABEL.sub("", ln).rstrip() for ln in lines[head + 1:first_opt]]
    stem = [ln for ln in stem if ln.strip()]
    return {"cut": head, "title": title, "stem": stem, "options": opts}


def find_mcqs(blocks: list[dict]) -> list[dict]:
    """Every multiple-choice question on a page, in order.

    Each entry: {style, start, end, answers (the correct letters: one for a
    multiple-choice item, several for a multiple-response one), hedge,
    options: [{letter, text, why}], stem: [lines], title, select (the number
    the question says to pick, or None), code (block index) and cut (line
    index) for an MCQ inside a code block}. Blocks start..end (inclusive) are replaced by the
    card; for style "code", block `start` is the code block, which is rendered
    up to line `cut` before the card.

    - "standard": a prose block of option lines, then a one-line answer marker.
    - "code": the question and options are the tail of a code block, then the
      answer marker (a heading or a one-line code block).
    - "verdict": one-line option blocks, each followed by a "✓ CORRECT. …" or
      "✗ Wrong. …" block; the ✓ options are the answer and each verdict is
      shown on reveal.
    """
    found: list[dict] = []
    taken = -1  # last block index already used by a card
    n = len(blocks)
    i = 0
    while i < n:
        b = blocks[i]
        # Verdict pairs (no answer marker).
        if b["kind"] == "prose" and len(b["lines"]) == 1 and i > taken:
            opts: list[dict] = []
            j = i
            while (j + 1 < n and blocks[j]["kind"] == "prose" and len(blocks[j]["lines"]) == 1
                   and blocks[j + 1]["kind"] == "prose"):
                mo = MCQ_OPTION.match(blocks[j]["lines"][0])
                mv = MCQ_VERDICT.match(blocks[j + 1]["lines"][0])
                if not (mo and mv):
                    break
                opts.append({"letter": mo.group(1), "text": mo.group(2), "why": mv.group(2).strip(),
                             "ok": mv.group(1) in "✓✔"})
                j += 2
            right = [o for o in opts if o.pop("ok")]
            if _letters_ok(opts) and right:
                stem = _stem(blocks, i)
                start = stem[0] if stem and stem[0] > taken else i
                found.append({"style": "verdict", "start": start, "end": j - 1,
                              "answers": [o["letter"] for o in right], "hedge": "", "options": opts,
                              "stem": stem[1] if start != i else [], "title": ""})
                taken = j - 1
                i = j
                continue
        # Answer marker: look at the block before it.
        ans = _answer(b) if i > 0 else None
        if ans and i - 1 > taken:
            p = blocks[i - 1]
            if p["kind"] == "prose":
                opts = []
                for ln in p["lines"]:
                    m = MCQ_OPTION.match(ln)
                    if not m:
                        opts = []
                        break
                    opts.append({"letter": m.group(1), "text": m.group(2), "why": ""})
                if _letters_ok(opts):
                    stem = _stem(blocks, i - 1)
                    start = stem[0] if stem and stem[0] > taken else i - 1
                    found.append({"style": "standard", "start": start, "end": i,
                                  "answers": ans[0], "hedge": ans[1], "options": opts,
                                  "stem": stem[1] if start != i - 1 else [], "title": ""})
                    taken = i
            elif p["kind"] == "code":
                cm = _code_mcq(p["lines"])
                if cm:
                    found.append({"style": "code", "start": i - 1, "end": i, "code": i - 1,
                                  "cut": cm["cut"], "answers": ans[0], "hedge": ans[1],
                                  "options": cm["options"], "stem": cm["stem"], "title": cm["title"]})
                    taken = i
        i += 1
    return _extend(blocks, found)


def _reason(line: str) -> tuple[str | None, str]:
    """(option letter, text after the label) when `line` is one option's reason."""
    for rx in MCQ_REASON:
        m = rx.match(line)
        if m:
            return m.group(1), line[m.end():].strip()
    return None, ""


def _extend(blocks: list[dict], found: list[dict]) -> list[dict]:
    """Widen each MCQ to the whole question: its title marker and setup before
    the options, and its explanation after the answer marker.

    Adds: range_start / range_end (every block the card replaces), marker (the
    title block, or None), title, context (block indices shown as the card's
    Scenario), context_cut ({code block index: line where the question starts}
    when the question sentence ended up at the end of a code block), stem, why
    (the Why panel: ("text", line) and ("block", index) items in order), dropped
    (labels the card's own panels replace), and each option's `why` becomes a
    list of reason lines ("Why A fails: …") shown under that option.
    """
    prev_end = -1
    owner = page_owner = None  # 1-based card numbers whose Scenario later cards share
    for k, m in enumerate(found):
        letters = {o["letter"]: o for o in m["options"]}
        for o in m["options"]:
            o["why"] = [o["why"]] if o["why"] else []
        m.update(marker=None, context=[], why=[], dropped=[], range_start=m["start"])
        if m["title"]:  # in-code MCQ: "MCQ 1.4: Distinguishing …" -> "Distinguishing …"
            m["title"] = MCQ_TITLE_PREFIX.sub("", m["title"], count=1).strip()
        stem = list(m["stem"])
        if m["style"] != "code":
            # Back to the line that opens this question, at most 10 blocks and
            # never into the previous question or past an implementation section.
            mk = None
            qlabel = None  # an unnumbered "Question: …" block passed on the way
            for j in range(m["start"] - 1, max(prev_end, m["start"] - 11), -1):
                b = blocks[j]
                line = b["lines"][0] if b["lines"] else ""
                if b["kind"] not in ("prose", "heading"):
                    continue  # code and tables can be part of the setup
                if MCQ_QLABEL.match(line) and qlabel is None:
                    qlabel = j
                    continue
                if MCQ_MARKER.match(line):
                    mk = j
                    break
                if _answer(b) or MCQ_BACK_STOP.match(line) or line.strip() == "---":
                    break
            if mk is None and qlabel is not None:
                m["context"] = list(range(qlabel, m["start"]))
                m["range_start"] = qlabel
            if mk is not None:
                line = blocks[mk]["lines"][0]
                if MCQ_SECTION.match(line):
                    first = mk + 1  # the case-study heading stays a page heading
                else:
                    first = mk
                    m["marker"] = mk
                    rest = MCQ_TITLE_PREFIX.sub("", line.replace("**", "").strip(), count=1).strip()
                    if rest.endswith("?") and not stem:
                        stem = [rest]  # "QUESTION 1: Which approach …?" is the question itself
                    else:
                        m["title"] = rest
                    m["marker_extra"] = [ln for ln in blocks[mk]["lines"][1:] if ln.strip()]
                m["context"] = list(range(mk + 1, m["start"]))
                m["range_start"] = first
        m["context_cut"] = {}
        if not stem and m["context"] and blocks[m["context"][-1]]["kind"] == "code":
            # The question sentence was pulled into the end of a code block
            # ("…What's the most effective next step?"): show it as the question
            # and render the code without it.
            ci = m["context"][-1]
            code = blocks[ci]["lines"]
            last = max((n for n, ln in enumerate(code) if ln.strip()), default=-1)
            q = code[last].strip() if last >= 0 else ""
            if q.endswith("?") and len(q.split()) >= 5 and q[:1].isupper():
                stem = [q]
                m["context_cut"][ci] = last
        m["stem"] = stem
        m["select"] = mcq_select(m)
        if m["start"] < m["end"] and blocks[m["start"]]["kind"] == "prose" and m["stem"] and m["style"] != "code":
            # A stem block labelled only "Question:" on its first line.
            first_line = blocks[m["start"]]["lines"][0]
            if MCQ_STEM_LABEL.sub("", first_line, count=1).strip() == "" and first_line.strip():
                m["dropped"].append(first_line)

        # The case-study setup before the question: into this card's Scenario,
        # or a pointer to the card that already shows it.
        owner, page_owner = _setup(blocks, m, k, prev_end, owner, page_owner)

        # Forward through the explanation.
        limit = found[k + 1]["start"] if k + 1 < len(found) else len(blocks)
        j = m["end"] + 1
        after_label = False  # the last block was only a label such as "Explanation:"
        items: list[tuple] = []  # ("reason", letter, line, intro) / ("text", line) / ("block", index) / ("label",)
        while j < limit:
            b = blocks[j]
            if b["kind"] in ("code", "table"):
                if not after_label:
                    break
                # A code sample or table the label introduces ("Inline Reasoning:" + table).
                items.append(("block", j))
                after_label = False
                j += 1
                continue
            if not b["lines"]:
                break
            first_line = b["lines"][0]
            # A label, or a line ending with ":" ("Why other options are suboptimal:"),
            # introduces the code sample or table right after it.
            after_label = (all(MCQ_LABEL.match(ln) or not ln.strip() for ln in b["lines"])
                           or b["lines"][-1].rstrip().endswith(":"))
            if (not MCQ_LABEL.match(first_line) and not _reason(first_line)[0]
                    and (MCQ_EXPL_END.match(first_line) or first_line.strip() == "---")):
                break
            lines = b["lines"]
            n = 0
            while n < len(lines):
                ln = lines[n]
                n += 1
                if not ln.strip():
                    continue
                if MCQ_LABEL.match(ln):
                    m["dropped"].append(ln)
                    items.append(("label",))
                    continue
                letter, rest = _reason(ln)
                if letter in letters and len(set(MCQ_OPTION_REF.findall(ln.upper()))) < 2:
                    # A reason that only introduces a list ("**Why B succeeds:**", "A - Wrong: … causes:").
                    intro = not rest.strip(" :*") or ln.rstrip(" *").endswith(":")
                    if not rest.strip(" :*") and n < len(lines) and not MCQ_LIST_ITEM.match(lines[n]):
                        ln = f"{ln.rstrip()} {lines[n].strip()}"  # "Why B Fails:" then its text (not a list)
                        n += 1
                    items.append(("reason", letter, ln.strip(), intro))
                else:
                    items.append(("text", ln.strip()))
            j += 1
            if MCQ_KEY.match(first_line):
                break
        _place(items, m, letters)
        m["range_end"] = j - 1
        prev_end = m["range_end"]
    return found


def _place(items: list[tuple], m: dict, letters: dict) -> None:
    """Put each explanation line where the reader expects it: under the option
    it explains. Lines naming an option go under it; general lines before the
    first such line ("B is correct because …", or the whole explanation when no
    line names an option) go under the correct option, or open the Why panel
    when there are several correct options (a multiple-response item, whose
    reasons must each name their option); lines between two options' reasons
    continue the earlier one. The Why panel keeps the rest:
    code and tables (with the line introducing them), Key Principle /
    Production Impact style lines and what follows them, and general lines
    after the last option's reason (unless that reason ended with ":" and
    they are its list)."""
    reasons = [n for n, it in enumerate(items) if it[0] == "reason"]
    first = reasons[0] if reasons else len(items)
    last = reasons[-1] if reasons else -1
    cur = None  # option the current run of general lines continues
    lead: list[str] = []  # general lines for the correct option
    for n, it in enumerate(items):
        kind = it[0]
        if kind == "label":
            cur = None if n > last else cur
            continue
        if kind == "block":
            m["why"].append(it)
            continue
        if kind == "reason":
            letters[it[1]]["why"].append(it[2])
            cur = it[1]
            continue
        line = it[1]
        nxt = items[n + 1][0] if n + 1 < len(items) else None
        if MCQ_WHY_EXTRA.match(line) or (line.endswith(":") and nxt == "block" and n >= first):
            m["why"].append(("text", line))
            cur = "why"
        elif cur == "why":
            m["why"].append(("text", line))
        elif n < first:
            lead.append(line)
        elif cur and (n < last or _continues(items, n)):
            letters[cur]["why"].append(line)
        else:
            m["why"].append(("text", line))
    if lead and len(m["answers"]) > 1:
        m["why"][:0] = [("text", line) for line in lead]
    elif lead and m["answers"][0] in letters:
        letters[m["answers"][0]]["why"][:0] = lead


def _continues(items: list[tuple], n: int) -> bool:
    """Line n follows an option's reason that ends with ":" (it is that reason's
    list), with only general lines in between."""
    for it in reversed(items[:n]):
        if it[0] == "reason":
            return it[3]
        if it[0] != "text":
            return False
    return False


def _setup(blocks: list[dict], m: dict, k: int, prev_end: int,
           owner: int | None, page_owner: int | None) -> tuple[int | None, int | None]:
    """Find the case-study setup before card k (0-based) and record it.

    Section setup: the blocks after the last "Case Study N" heading before the
    card. Page-top setup (first card): from the first "Scenario…" label after
    the page title, even above the first section heading. Without either, the
    blocks after the previous card from the first "Scenario…" label. Only what
    follows the last SETUP_STOP block counts (a worked answer or reference
    table is not setup). Scenario label lines are dropped (the panel is
    labelled) and a "Scenario: " prefix is stripped; headings that are not
    labels (sections, "MCQ Case Studies") are rendered before the card.

    Sets m["setup"] (blocks shown first in the Scenario panel), m["setup_out"]
    (headings), m["setup_ref"] (the card whose Scenario this one shares) and
    m["setup_lines"] ({block: shown lines} for prose with labels removed, also
    applied to the card's own context). Returns the new (owner, page_owner).
    """
    m.update(setup=[], setup_out=[], setup_ref=None, setup_lines={})
    if m["style"] == "code":
        return owner, page_owner  # the code above an in-code MCQ is not its setup
    rs = m["range_start"]
    lo = max(prev_end + 1, 1)  # block 0 is the page title

    def text(i: int) -> str:
        b = blocks[i]
        return b["lines"][0] if b["kind"] in ("prose", "heading") and b["lines"] else ""

    secs = [i for i in range(lo, rs) if SETUP_SECTION.match(text(i))]
    starts = [i for i in range(lo, rs) if SETUP_START.match(text(i)) and not SETUP_SECTION.match(text(i))]
    s = None
    if secs:
        s = secs[-1] + 1
        if k == 0 and starts and starts[0] < secs[0]:
            s = starts[0]
    elif starts:
        s = starts[0]
    page_top = k == 0 and s is not None and (not secs or s < secs[0])
    run = list(range(s, rs)) if s is not None else []
    stops = [i for i in run if (t := text(i)) and (SETUP_STOP.match(t) or MCQ_BACK_STOP.match(t)
                                                    or t.strip() == "---" or _answer(blocks[i]))]
    if stops:
        run = [i for i in run if i > stops[-1]]

    setup, out = [], []
    for i in run:
        b = blocks[i]
        if b["kind"] == "heading":
            if SETUP_LABEL.match(b["lines"][0]):
                m["dropped"].append(b["lines"][0])
            else:
                out.append(i)
        elif b["kind"] == "prose":
            if _setup_lines(blocks, m, i):
                setup.append(i)
        else:
            setup.append(i)
    for i in m["context"]:
        if blocks[i]["kind"] == "prose":
            _setup_lines(blocks, m, i)

    # "MCQ Question 3: Title", then the scenario, then a bare "MCQ Question 3":
    # the titled line above is the card's title.
    i0 = (run[0] if setup else m["range_start"]) - 1
    t0 = text(i0) if i0 > prev_end else ""
    if (not m["title"] and m["marker"] is not None and t0 and i0 not in out
            and MCQ_MARKER.match(t0) and not MCQ_SECTION.match(t0) and not MCQ_QLABEL.match(t0)):
        title = MCQ_TITLE_PREFIX.sub("", t0.replace("**", "").strip(), count=1).strip()
        if title and not title.endswith("?"):
            m["title"] = title
            m["dropped"].append(t0)
            run = [i0] + run
            if not setup:
                m["range_start"] = i0
    if setup:
        m["setup"], m["setup_out"] = setup, out
        m["range_start"] = run[0]
        owner = k + 1
        if page_top:
            page_owner = k + 1
    else:
        if secs:
            owner = None  # a new section with no setup of its own
        ref = owner or page_owner
        if ref and ref != k + 1:
            m["setup_ref"] = ref
    return owner, page_owner


def _setup_lines(blocks: list[dict], m: dict, i: int) -> bool:
    """Record prose block i's lines without scenario labels; False when nothing is left."""
    lines = blocks[i]["lines"]
    keep = []
    for ln in lines:
        if SETUP_LABEL.match(ln) or (MCQ_QLABEL.match(ln) and not MCQ_STEM_LABEL.sub("", ln, count=1).strip()):
            m["dropped"].append(ln)
            continue
        keep.append(SETUP_PREFIX.sub("", ln, count=1) if SETUP_PREFIX.match(ln) else ln)
    keep = [ln for ln in keep if ln.strip()]
    if keep != lines:
        m["setup_lines"][i] = keep
    return bool(keep)


def mcq_warnings(slug: str, blocks: list[dict], mcqs: list[dict]) -> list[str]:
    """Answer markers that found no options, answers that name no option, and
    multiple-response items whose question and answer disagree on how many to
    select or whose correct options lack their own reason."""
    warnings: list[str] = []
    ends = {m["end"] for m in mcqs}
    for i, b in enumerate(blocks):
        if _answer(b) and i not in ends:
            warnings.append(f"{slug}[{i}]: answer marker with no options before it: {b['lines'][0][:60]!r}")
    for m in mcqs:
        at = f"{slug}[{m['start']}]"
        opts = {o["letter"]: o for o in m["options"]}
        letters, answers, n = "".join(opts), m["answers"], len(m["answers"])
        for a in answers:
            if a not in opts:
                warnings.append(f"{at}: answer {a} is not one of {letters}")
        if len(set(answers)) != n:
            warnings.append(f"{at}: answer {', '.join(answers)} names an option twice")
        if not 3 <= len(letters) <= 5:
            warnings.append(f"{at}: {len(letters)} options")
        if n > 1 and m["select"] is None:
            warnings.append(f"{at}: {n} correct answers, but the question doesn't say how many to select")
        elif m["select"] is not None and m["select"] != n:
            warnings.append(f"{at}: the question says select {m['select']}, the answer names {n}")
        if n > 1 and len(letters) < n + 2:
            warnings.append(f"{at}: select {n} from only {len(letters)} options")
        if not m["why"] and not any(o["why"] for o in m["options"]):
            warnings.append(f"{at}: no explanation found after the answer")
        if not m["stem"] and not m["title"]:
            warnings.append(f"{at}: no title and no question text")
        if n == 1:
            if answers[0] in opts and not opts[answers[0]]["why"] and not m["why"]:
                warnings.append(f"{at}: the correct option has no explanation")
        else:
            # Several correct options: general lines go to the Why panel, so each needs its own reason.
            bare = [a for a in answers if a in opts and not opts[a]["why"]]
            if bare:
                warnings.append(f"{at}: correct option {', '.join(bare)} has no reason of its own")
    return warnings


# Words that give a wrong option away (content/mcq-style.md, "The options").
MCQ_GIVEAWAY = re.compile(
    r"\b(?:discard\w*|hid(?:e|es|ing)|ignor\w+|skip\w*|hope|just|simply|randomly|manually|always|never|entirely)\b",
    re.I,
)
# The longest correct option in the official sample questions, relative to the
# average wrong option. Above it, length gives the answer away.
MCQ_MAX_RATIO = 1.35


def mcq_balance(slug: str, mcqs: list[dict], stats: dict, exempt: set[int] | None = None) -> list[str]:
    """Count the answer tells content/mcq-style.md rules out, and warn per card.

    Adds to `stats`, for single-answer cards: letters ({letter: cards keyed to
    it}), longest (cards whose correct option is strictly the longest) and
    ratios (correct length / average wrong length, one per card). Multiple-
    response cards are counted apart in stats["multi"]: cards, select ({N:
    cards}), letters (how often each letter is one of the correct ones),
    longest (cards whose correct options are all longer than every wrong one)
    and ratios (average correct / average wrong length). giveaways counts
    giveaway words in wrong options of both kinds.

    Warns when a correct option is over MCQ_MAX_RATIO times the average wrong
    option, when a wrong option has a giveaway word, and on the third card in a
    row on a page with the same answer. Cards numbered in `exempt` (the official
    sample questions, kept verbatim) count toward letters, longest and ratios,
    but not toward giveaways, and get no length or word warning.
    """
    warnings: list[str] = []
    run: list[str] = []
    for k, m in enumerate(mcqs, 1):
        answers = m["answers"]
        key = ", ".join(answers)
        multi = len(answers) > 1
        bucket = stats.setdefault("multi", {}) if multi else stats
        if multi:
            bucket["cards"] = bucket.get("cards", 0) + 1
            sel = bucket.setdefault("select", {})
            sel[len(answers)] = sel.get(len(answers), 0) + 1
        letters = bucket.setdefault("letters", {})
        for a in answers:
            letters[a] = letters.get(a, 0) + 1
        run = [*run[-2:], key]
        if len(run) == 3 and len(set(run)) == 1:
            warnings.append(f"{slug} question {k}: third answer {key} in a row")
        lens = {o["letter"]: len(o["text"]) for o in m["options"]}
        right = [lens[a] for a in answers if a in lens]
        wrong = [n for letter, n in lens.items() if letter not in answers]
        if not wrong or len(right) != len(answers):
            continue
        avg_wrong = sum(wrong) / len(wrong)
        ratio = sum(right) / len(right) / avg_wrong
        bucket.setdefault("ratios", []).append(ratio)
        bucket["longest"] = bucket.get("longest", 0) + (min(right) > max(wrong))
        top = max(right) / avg_wrong  # the longest correct option, for a multiple-response card
        if exempt and k in exempt:
            continue
        words = [f"{o['letter']} {w!r}" for o in m["options"] if o["letter"] not in answers
                 for w in MCQ_GIVEAWAY.findall(o["text"])]
        stats["giveaways"] = stats.get("giveaways", 0) + len(words)
        if top > MCQ_MAX_RATIO:
            what = "correct option" if not multi else "longest correct option"
            warnings.append(f"{slug} question {k}: {what} is {top:.2f}x the average wrong option")
        if words:
            warnings.append(f"{slug} question {k}: giveaway word in a wrong option ({', '.join(words)})")
    return warnings


# ------------------------------------------------------------ practice assessments
#
# content/assessments/ holds six practice exams of 60 questions each, at the
# blueprint's domain weights (exam guide sections 3-5). Each one covers the whole
# syllabus: all 30 task statements and all six scenarios, mixed, in the order
# listed ({"title", "items": [...]}). The real exam draws four of the six
# scenarios; covering all six leaves no topic out. Every item has its `scenario`
# (1-6), which the reader sees as a tag. Every question is one of three kinds,
# and none is used twice across the six:
#
# - {"ref": "task-1-5#2", "domain", "task", "check"}: card 2 of that site page,
#   as find_mcqs() reads it now. `check` is the card's title (or the first 60
#   characters of its question), so a workbook edit that renumbers cards shows up
#   as a warning instead of a silently different question.
# - {"guide": 7}: official sample question 7 (guide-samples.json, verbatim).
# - a new question written for the assessment: {"id", "domain", "task", "title",
#   "setup", "stem", "options": [{"letter", "text", "why"}], "answers", "why"},
#   plus "select": 2 for a multiple-response item. setup and why lines are text,
#   or {"code": [lines]} / {"table": [[cells]]} for a block.
# - {"todo": true, "id", "domain", "task"}: a slot still to be written. A form
#   with any left is pending: it gets no page.
#
# Each item becomes an MCQ dict shaped like find_mcqs() output plus the blocks
# its indices point into (the source page's, or synthetic ones), so the site
# draws every question with the same render_mcq() as on the content pages.

ASSESS_DIR = CONTENT / "assessments"
ASSESS_QUOTA = {1: 16, 2: 11, 3: 12, 4: 12, 5: 9}  # items per domain in one assessment (27/18/20/20/15%)
ASSESS_SCENARIOS = range(1, 7)  # every assessment uses all six
ASSESS_PER_SCENARIO = (8, 13)  # fewest and most items per scenario in one assessment
ASSESS_PER_TASK = 3  # at most this many items on one task statement; every task has at least one
ASSESS_DROP = re.compile(r"^\s*Difficulty:\s.*\bDomain:", re.I)  # setup lines left out of an assessment card
# Words that point at another card on the site page; in an assessment "Question 2" is a different question.
ASSESS_REWORD = [
    (re.compile(r" \(see Question \d+\)"), ""),
    (re.compile(r"the isolation (?:that )?Question \d+ (?:requires|sets up)"), "the isolation between the two passes"),
    (re.compile(r", as in case study \d+"), ""),
]
ASSESS_POINTER = re.compile(r"\b(?:Question|MCQ|case study) \d", re.I)  # any left over is a warning
DOMAINS = {
    1: "Agentic Architecture & Orchestration",
    2: "Tool Design & MCP Integration",
    3: "Claude Code Configuration & Workflows",
    4: "Prompt Engineering & Structured Output",
    5: "Context Management & Reliability",
}


def _synthetic(q: dict) -> tuple[dict, list[dict]]:
    """A guide or new question as an MCQ dict plus the blocks its setup and Why
    panel point into."""
    blocks: list[dict] = []

    def block(x) -> int:
        if isinstance(x, dict) and "code" in x:
            blocks.append({"kind": "code", "lines": list(x["code"]), "rows": []})
        elif isinstance(x, dict) and "table" in x:
            blocks.append({"kind": "table", "lines": [], "rows": [list(r) for r in x["table"]]})
        else:
            blocks.append({"kind": "prose", "lines": [x] if isinstance(x, str) else list(x), "rows": []})
        return len(blocks) - 1

    setup = [block(x) for x in q.get("setup", [])]
    why = [("text", x) if isinstance(x, str) else ("block", block(x)) for x in q.get("why", [])]
    m = {
        "style": "standard", "start": 0, "end": 0, "answers": list(q["answers"]), "hedge": "",
        "options": [{"letter": o["letter"], "text": o["text"], "why": list(o.get("why", []))}
                    for o in q["options"]],
        "stem": list(q["stem"]), "title": q.get("title", ""), "select": q.get("select"),
        "why": why, "setup": setup, "context": [], "context_cut": {}, "setup_lines": {},
        "setup_out": [], "setup_ref": None, "marker_extra": [], "dropped": [],
    }
    if m["select"] is None and len(m["answers"]) > 1:
        m["select"] = mcq_select(m)
    return m, blocks


def _site_card(ref: str, pages: dict, mcqs: dict) -> tuple[dict, list[dict]] | None:
    """Card k of a site page, ready to stand alone: a "same scenario as
    Question k" link becomes that card's setup, and page headings the card
    carried along stay on the page."""
    slug, _, k = ref.partition("#")
    cards = mcqs.get(slug)
    if cards is None or not k.isdigit() or not 1 <= int(k) <= len(cards):
        return None
    m = dict(cards[int(k) - 1])
    if m["setup_ref"]:
        src = cards[m["setup_ref"] - 1]
        m["setup"] = [*src["setup"], *[i for i in m["setup"] if i not in src["setup"]]]
        m["setup_lines"] = {**src["setup_lines"], **m["setup_lines"]}
        m["setup_ref"] = None
    m["setup_out"] = []
    # A "Difficulty: Hard | Domain: 1.5 (…)" line would name the topic before the reader answers.
    empty = set()
    for i in m["setup"] + m["context"]:
        b = pages[slug]["blocks"][i]
        if b["kind"] != "prose":
            continue
        lines = m["setup_lines"].get(i, b["lines"])
        keep = [ln for ln in lines if not ASSESS_DROP.match(ln)]
        if not keep:
            empty.add(i)
        elif keep != lines:
            m["setup_lines"] = {**m["setup_lines"], i: keep}
    if empty:
        m["setup"] = [i for i in m["setup"] if i not in empty]
        m["context"] = [i for i in m["context"] if i not in empty]
    for i in m["setup"] + m["context"]:
        b = pages[slug]["blocks"][i]
        lines = m["setup_lines"].get(i, b["lines"])
        if b["kind"] == "prose" and (new := [_reword(ln) for ln in lines]) != lines:
            m["setup_lines"] = {**m["setup_lines"], i: new}
    m["stem"] = [_reword(ln) for ln in m["stem"]]
    m["options"] = [{**o, "text": _reword(o["text"]), "why": [_reword(w) for w in o["why"]]} for o in m["options"]]
    m["why"] = [(kind, _reword(v) if kind == "text" else v) for kind, v in m["why"]]
    return m, pages[slug]["blocks"]


def _reword(line: str) -> str:
    for pattern, new in ASSESS_REWORD:
        line = pattern.sub(new, line)
    return line


def _pointers(m: dict, blocks: list[dict]) -> list[str]:
    """Lines of an assessment card that still point at another question by number."""
    lines = [ln for i in m["setup"] + m["context"] for ln in m["setup_lines"].get(i, blocks[i]["lines"])]
    lines += m["stem"] + [w for o in m["options"] for w in [o["text"], *o["why"]]]
    lines += [v for kind, v in m["why"] if kind == "text"]
    return [ln for ln in lines if ASSESS_POINTER.search(ln)]


def _card_check(m: dict) -> str:
    return m["title"] or " ".join(m["stem"])[:60]


def load_assessments(pages: list[dict], mcqs: dict[str, list[dict]]) -> tuple[list[dict], list[str], dict]:
    """The practice assessments, each a list of resolved items in exam order.

    `pages` are the content pages (collect()), `mcqs` their find_mcqs() cards
    by slug. Returns (forms, warnings, stats). A form is {"slug", "n", "title",
    "items", "scenarios", "pending"}; an item is {"kind" (site / guide / new),
    "domain", "task", "scenario", "ref", "m", "blocks", "label", "href"};
    `scenarios` is {number: {"id", "title", "intro", "page"}} for the scenarios
    its items use. Forms with "todo" slots left are returned with pending > 0
    and no items rendered.
    """
    warnings: list[str] = []
    stats: dict = {"site": 0, "guide": 0, "new": 0, "pending": 0, "repeats": 0}
    if not ASSESS_DIR.is_dir():
        return [], warnings, stats
    by_slug = {p["slug"]: p for p in pages}
    scen = json.loads((ASSESS_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    guide = {q["n"]: q for q in json.loads((ASSESS_DIR / "guide-samples.json").read_text(encoding="utf-8"))["questions"]}
    seen: dict[str, str] = {}
    forms: list[dict] = []
    for path in sorted(ASSESS_DIR.glob("assessment-*.json"), key=lambda p: int(re.sub(r"\D", "", p.stem))):
        spec = json.loads(path.read_text(encoding="utf-8"))
        n = int(re.sub(r"\D", "", path.stem))
        form = {"slug": path.stem, "n": n, "title": spec.get("title", f"Practice Assessment {n}"),
                "items": [], "scenarios": {}, "pending": 0}
        for raw in spec["items"]:
            key = raw.get("ref") or (f"guide{raw['guide']}" if "guide" in raw else raw.get("id", "?"))
            if key in seen:
                stats["repeats"] += 1
                warnings.append(f"{path.stem}: {key} is also in {seen[key]}")
            seen[key] = path.stem
            if raw.get("todo"):
                form["pending"] += 1
                continue
            sid = raw.get("scenario")
            if str(sid) not in scen:
                warnings.append(f"{path.stem}: {key} has no scenario ({sid!r})")
                continue
            item = {"scenario": sid, "ref": key, "href": None}
            if "ref" in raw:
                got = _site_card(raw["ref"], by_slug, mcqs)
                if got is None:
                    warnings.append(f"{path.stem}: {raw['ref']} names no card")
                    continue
                item["m"], item["blocks"] = got
                slug, _, k = raw["ref"].partition("#")
                now = _card_check(mcqs[slug][int(k) - 1])
                if raw.get("check") and now != raw["check"]:
                    warnings.append(f"{path.stem}: {raw['ref']} is now {now[:50]!r}, "
                                    f"not {raw['check'][:50]!r} (cards renumbered?)")
                p = by_slug[slug]
                item.update(kind="site", domain=raw["domain"], task=raw["task"],
                            label=f'{p["serial"]}, Question {k}', href=f"{slug}.html#mcq-{k}-question")
                if slug.startswith("task-") and slug[5:].replace("-", ".") != raw["task"]:
                    warnings.append(f"{path.stem}: {raw['ref']} tagged task {raw['task']}")
                stats["site"] += 1
            elif "guide" in raw:
                q = guide.get(raw["guide"])
                if q is None:
                    warnings.append(f"{path.stem}: no official sample {raw['guide']}")
                    continue
                item["m"], item["blocks"] = _synthetic(q)
                item.update(kind="guide", domain=q["domain"], task=q["task"], guide=q["n"],
                            label=f'Official sample question {q["n"]} (Exam Guide, section 9)')
                if q["scenario"] != sid:
                    warnings.append(f"{path.stem}: official sample {q['n']} is scenario {q['scenario']}, filed under {sid}")
                stats["guide"] += 1
            else:
                item["m"], item["blocks"] = _synthetic(raw)
                item.update(kind="new", domain=raw["domain"], task=raw["task"],
                            label="Written for the practice assessments")
                if raw.get("source"):  # a question about a file of a live project: "live-domain1#/hooks/normalize.py"
                    item["source"] = raw["source"]
                warnings.extend(_new_warnings(path.stem, raw, item["m"]))
                stats["new"] += 1
            warnings.extend(f"{path.stem}: {key} points at another question: {ln[:80]!r}"
                            for ln in _pointers(item["m"], item["blocks"]))
            form["items"].append(item)
        for sid in sorted({it["scenario"] for it in form["items"]}):
            info = scen[str(sid)]
            form["scenarios"][sid] = {"id": sid, "title": info["title"], "intro": info["intro"], "page": info.get("page")}
        stats["pending"] += form["pending"]
        if not form["pending"]:
            tasks = {s[5:].replace("-", ".") for s in by_slug if re.fullmatch(r"task-\d+-\d+", s)}
            warnings.extend(_form_warnings(form, tasks))
        forms.append(form)
    # Every site card and official sample belongs in exactly one assessment, once all of them are written.
    if forms and not stats["pending"]:
        unused = [f"{s}#{k}" for s, cards in mcqs.items() for k in range(1, len(cards) + 1) if f"{s}#{k}" not in seen]
        unused += [f"guide{n}" for n in guide if f"guide{n}" not in seen]
        stats["unused"] = len(unused)
        if unused:
            warnings.append(f"not in any assessment: {', '.join(unused[:12])}{' …' if len(unused) > 12 else ''}")
    return forms, warnings, stats


def _new_warnings(form: str, raw: dict, m: dict) -> list[str]:
    """Shape rules for a question written for an assessment (content/mcq-style.md)."""
    at = f"{form} {raw.get('id', '?')}"
    out = mcq_warnings(at, [], [m])
    n = len(m["answers"])
    want = 5 if n > 1 else 4
    if len(m["options"]) != want:
        out.append(f"{at}: {len(m['options'])} options (want {want})")
    if [o["letter"] for o in m["options"]] != list("ABCDE"[:len(m["options"])]):
        out.append(f"{at}: option letters out of order")
    if not all(o["why"] for o in m["options"]):
        out.append(f"{at}: an option has no reason")
    if not m["stem"] or not re.search(r"\?\s*(\((?:select|choose)[^)]*\))?\s*$", m["stem"][-1], re.I):
        out.append(f"{at}: the question doesn't end with '?'")
    if n > 1 and raw.get("select") != n:
        out.append(f"{at}: select {raw.get('select')} but {n} answers")
    if not m["title"]:
        out.append(f"{at}: no title")
    if not 1 <= raw.get("domain", 0) <= 5 or not str(raw.get("task", "")).startswith(f"{raw.get('domain')}."):
        out.append(f"{at}: domain {raw.get('domain')} / task {raw.get('task')} don't match")
    return out


def _form_warnings(form: dict, tasks: set[str]) -> list[str]:
    """Blueprint checks for a finished assessment: the domain weights, and the
    whole syllabus (every task statement in `tasks`, every scenario), mixed."""
    out = []
    items = form["items"]
    dom = Counter(it["domain"] for it in items)
    for d, want in ASSESS_QUOTA.items():
        if dom[d] != want:
            out.append(f"{form['slug']}: domain {d} has {dom[d]} items, the blueprint wants {want}")
    per = Counter(it["task"] for it in items)
    for t in sorted(tasks | set(per)):
        if not 1 <= per[t] <= ASSESS_PER_TASK or t not in tasks:
            out.append(f"{form['slug']}: task {t} has {per[t]} items, want 1 to {ASSESS_PER_TASK}")
    scn = Counter(it["scenario"] for it in items)
    lo, hi = ASSESS_PER_SCENARIO
    for n in ASSESS_SCENARIOS:
        if not lo <= scn[n] <= hi:
            out.append(f"{form['slug']}: scenario {n} has {scn[n]} items, want {lo} to {hi}")
    for k, (a, b) in enumerate(zip(items, items[1:]), 1):
        if a["scenario"] == b["scenario"] or a["task"] == b["task"]:
            out.append(f"{form['slug']}: questions {k} and {k + 1} share a scenario or task; mix them")
    return out
