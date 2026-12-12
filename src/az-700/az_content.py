"""The AZ-700 study content and the checks the build runs on it.

Everything on the site is hand-written JSON under `content/`:

- `content/pages/<slug>.json`: one study page each (16 skill pages keyed to the
  exam's skills-measured list, 6 case-study scenarios). A page holds its blocks
  (headings, prose, tables, code samples with their line-by-line notes, and
  multiple-choice questions) and its explainer flow. `load_pages()` turns each
  into the page dict the renderer draws.
- `content/workflows.json`: the `pipeline` explainer on the home page.
- `content/journeys.json`: the site-wide workflows and their decision trees.
- `content/concepts.json` + `content/concepts/*.json`: the exam layer behind the
  cheat sheets and the Mindmap.
- `content/assessments/`: the practice exams.

A code note whose text starts `Step n:` marks where step n of the page's flow
happens in the code; the flow links to it.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from az_parse import BOX_DRAWING, LANG_FAMILY, comment_spans

HERE = Path(__file__).parent
CONTENT = HERE / "content"  # every page, flow, question and concept, written by hand

# A line made only of brackets, quotes and punctuation (`});`, `"""`, `---`).
TRIVIAL = re.compile(r"""^[\s()\[\]{},;:'"`\-=_*#/<>|.!?+~^&%$@\\]*$""")

# A note that marks where a flow step happens: "Step 3: …" or "Steps 3-4: …".
STEP_MARK = re.compile(r"^Steps? (\d+)(?:\s*[–-]\s*(\d+))?:\s")

# Flow limits: short steps in at most 4 lanes of 2-6 steps.
MAX_LANES, MAX_STEPS, MAX_STEP_CHARS, MAX_LABEL = 4, 6, 42, 24
# Decision cards on the site-wide workflows (content/journeys.json): one short
# question, 2-4 options that fit side by side, and one line for the trap.
MAX_QUESTION, MAX_OPTIONS, MAX_OPTION_NAME, MAX_WHEN, MAX_TRAP = 70, 4, 28, 110, 140
# Decision trees: each check, and each answer's code example.
MAX_ASK, MAX_CODE_LINES, MAX_CODE_WIDTH = 90, 8, 64
CODE_LANGS = ("bash", "powershell", "bicep", "json", "kql", "yaml", "text")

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


def comment_marker(lines: list[str], lang: str | None = None) -> str:
    """The comment syntax explanations use inside this block: `//` or `#`."""
    if lang:
        return "//" if LANG_FAMILY.get(lang.lower()) == "js" else "#"
    joined = "\n".join(lines)
    if re.search(r"^\s*//", joined, re.M) or re.search(r"^\s*[\[{]", joined, re.M):
        return "//"
    return "#"  # shell, PowerShell, YAML and plain text


def code_label(lines: list[str], lang: str | None = None, file: str | None = None) -> tuple[str | None, str | None]:
    """(file name, language) for a code block's strip; either may be None.

    The page JSON names both, so nothing is guessed: a wrong label is worse than none.
    """
    name = LANG_LABEL.get((lang or "").lower(), lang or None)
    return (file or None), name


def note_steps(text: str) -> list[int]:
    """The flow steps a note marks ("Step 3: …" -> [3], "Steps 3-5: …" -> [3, 4, 5])."""
    m = STEP_MARK.match(text)
    if not m:
        return []
    a = int(m.group(1))
    z = int(m.group(2) or a)
    return list(range(a, z + 1)) if a <= z else []





def attach_notes(slug: str, blocks: list[dict], stats: dict) -> None:
    """Turn each code block's inline `summary` and `notes` (from its page JSON)
    into the `notes` dict the renderer draws, and count coverage.

    `notes` is {"summary", "marker", "items": [{"from", "to", "text"}]} with
    1-based inclusive line ranges. Updates `stats`: blocks, annotated, missing
    (code blocks with no notes), uncovered (lines that need a note but have
    none) and bad (notes outside the block or with no text). Code inside a
    question's scenario (`in_mcq`) may go without notes.
    """
    for i, b in enumerate(blocks):
        if b["kind"] != "code":
            continue
        raw = b.pop("_notes", None)
        summary = str(b.pop("_summary", "") or "").strip()
        if b.get("in_mcq") and not raw:
            continue
        stats["blocks"] = stats.get("blocks", 0) + 1
        if not raw:
            stats.setdefault("missing", []).append(f"{slug}[{i}]")
            continue
        n = len(b["lines"])
        items = []
        for note in raw:
            lo, hi = int(note["from"]), int(note.get("to", note["from"]))
            # Drop (and count) notes pointing outside the block or with no text.
            if not (1 <= lo <= hi <= n) or not str(note.get("text", "")).strip():
                stats["bad"] = stats.get("bad", 0) + 1
                stats.setdefault("bad_at", []).append(f"{slug}[{i}] {lo}-{hi}")
                continue
            items.append({"from": lo, "to": hi, "text": str(note["text"]).strip()})
        items.sort(key=lambda x: (x["from"], x["to"]))  # render top to bottom
        # Every line that needs explaining should fall inside some note's range.
        covered = {ln for it in items for ln in range(it["from"], it["to"] + 1)}
        for k, segs in enumerate(comment_spans(b["lines"], b.get("lang")), 1):
            if needs_note(segs) and k not in covered:
                stats["uncovered"] = stats.get("uncovered", 0) + 1
                stats.setdefault("uncovered_at", []).append(f"{slug}[{i}] line {k}")
        b["notes"] = {"summary": summary, "marker": comment_marker(b["lines"], b.get("lang")), "items": items}
        stats["annotated"] = stats.get("annotated", 0) + 1


# ------------------------------------------------------------ pages

LANG_LABEL = {
    "bash": "Azure CLI", "azcli": "Azure CLI", "shell": "Shell", "powershell": "PowerShell",
    "bicep": "Bicep", "json": "JSON", "jsonc": "JSON", "kql": "KQL", "yaml": "YAML", "text": "Text",
}

# The eight modules of the Microsoft Learn path for AZ-700, by slug.
LEARN = "https://learn.microsoft.com/en-us/training/modules/"
MODULES = {
    "introduction-to-azure-virtual-networks": "Introduction to Azure Virtual Networks",
    "design-implement-hybrid-networking": "Design and implement hybrid networking",
    "design-implement-azure-expressroute": "Design and implement Azure ExpressRoute",
    "load-balancing-non-https-traffic-azure": "Load balance non-HTTP(S) traffic in Azure",
    "load-balancing-https-traffic-azure": "Load balance HTTP(S) traffic in Azure",
    "design-implement-network-security-monitoring": "Design and implement network security",
    "design-implement-private-access-to-azure-services": "Design and implement private access to Azure services",
    "design-implement-network-monitoring": "Design and implement network monitoring",
}
PAGE_GROUPS = {"skill": "Skills Measured", "scenario": "Case Studies"}


def _block(x, extra: dict | None = None) -> dict:
    """A page JSON block as a renderer block: {kind, lines, rows} plus, for code,
    its language, file name and (until attach_notes runs) its raw notes."""
    if isinstance(x, str):
        x = {"p": [x]}
    if "h" in x:
        b = {"kind": "heading", "lines": [str(x["h"])], "rows": []}
    elif "p" in x:
        b = {"kind": "prose", "lines": [x["p"]] if isinstance(x["p"], str) else [str(t) for t in x["p"]], "rows": []}
    elif "code" in x:
        b = {"kind": "code", "lines": [str(t) for t in x["code"]], "rows": [], "lang": x.get("lang")}
        if x.get("file"):
            b["file"] = x["file"]
        b["_notes"] = x.get("notes")
        b["_summary"] = x.get("summary", "")
    elif "table" in x:
        b = {"kind": "table", "lines": [], "rows": [[str(c) for c in r] for r in x["table"]]}
    else:
        raise ValueError(f"unknown block {list(x)[:3]}")
    if extra:
        b.update(extra)
    return b


def _mcq_blocks(q: dict, blocks: list[dict], k: int) -> dict:
    """Append question `q` to `blocks` as plain text and return its MCQ dict.

    The blocks read as the question would on paper (title, setup, question,
    options, answer, reasons); the dict points at them, so the card replaces
    exactly this run (range_start..range_end) and its Scenario and Why panels
    render the setup and Why blocks with their notes.
    """
    start = len(blocks)
    title = str(q.get("title", "")).strip()
    blocks.append({"kind": "heading", "lines": [f"Question {k}: {title}" if title else f"Question {k}"], "rows": []})
    setup = []
    for x in q.get("setup", []):
        blocks.append(_block(x, {"in_mcq": True}))
        setup.append(len(blocks) - 1)
    stem = [q["stem"]] if isinstance(q["stem"], str) else list(q["stem"])
    blocks.append({"kind": "prose", "lines": list(stem), "rows": []})
    stem_at = len(blocks) - 1
    options = [{"letter": o["letter"], "text": str(o["text"]).strip(),
                "why": [o["why"]] if isinstance(o.get("why"), str) else list(o.get("why", []))}
               for o in q["options"]]
    blocks.append({"kind": "prose", "lines": [f'{o["letter"]}) {o["text"]}' for o in options], "rows": []})
    answers = list(q["answers"])
    blocks.append({"kind": "prose", "rows": [], "lines": [
        ("Correct answers: " if len(answers) > 1 else "Correct answer: ") + ", ".join(answers)]})
    answer_at = len(blocks) - 1
    reasons = [f'{o["letter"]}: {w}' for o in options for w in o["why"]]
    if reasons:
        blocks.append({"kind": "prose", "lines": reasons, "rows": []})
    why = []
    for x in q.get("why", []):
        if isinstance(x, str):
            why.append(("text", x))
        else:
            blocks.append(_block(x, {"in_mcq": True}))
            why.append(("block", len(blocks) - 1))
    text_why = [v for kind, v in why if kind == "text"]
    if text_why:
        blocks.append({"kind": "prose", "lines": text_why, "rows": []})
    m = {
        "style": "standard", "start": stem_at, "end": answer_at, "range_start": start,
        "range_end": len(blocks) - 1, "answers": answers, "hedge": "", "options": options,
        "stem": stem, "title": title, "select": q.get("select"), "why": why, "setup": setup,
        "context": [], "context_cut": {}, "setup_lines": {}, "setup_out": [], "setup_ref": None,
        "marker_extra": [], "dropped": [],
    }
    if m["select"] is None and len(answers) > 1:
        m["select"] = mcq_select(m)
    return m


def load_pages(stats: dict) -> tuple[list[dict], dict[str, dict]]:
    """Every page in content/pages/, in site order, and their explainer flows.

    A page file is {serial, title, domain?, modules: [slug], objectives?, intro?,
    flow?: {title, problem, solution, lanes}, blocks: [...]}. Its slug is the
    file name ("task-1-1" for Skill 1.1, "scenario-2"). Blocks are {"h"}, {"p"},
    {"table"}, {"code", "lang", "file"?, "summary", "notes"} or {"mcq"}.
    """
    pages: list[dict] = []
    flows: dict[str, dict] = {}
    for f in sorted((CONTENT / "pages").glob("*.json")):
        raw = json.loads(f.read_text(encoding="utf-8"))
        slug = f.stem
        kind = "scenario" if slug.startswith("scenario-") else "skill"
        nums = [int(x) for x in re.findall(r"\d+", slug)]
        blocks: list[dict] = []
        mcqs: list[dict] = []
        for x in raw.get("blocks", []):
            if isinstance(x, dict) and "mcq" in x:
                mcqs.append(_mcq_blocks(x["mcq"], blocks, len(mcqs) + 1))
            else:
                blocks.append(_block(x))
        attach_notes(slug, blocks, stats)
        if raw.get("flow"):
            lanes, n = _number_lanes(raw["flow"].get("lanes", []))
            flows[slug] = {**raw["flow"], "pages": [slug], "lanes": lanes, "step_count": n}
        pages.append({
            "serial": raw["serial"], "title": raw["title"], "slug": slug,
            # Skills are grouped by domain ("Domain 3 · Application delivery services"), as in AZ-305.
            "group": f"Domain {nums[0]} · {DOMAINS[nums[0]]}" if kind == "skill" else PAGE_GROUPS[kind],
            "domain": raw.get("domain"),
            "sort": (0 if kind == "skill" else 1, *nums),
            "source": f"content/pages/{f.name}",
            "modules": [m for m in raw.get("modules", []) if m in MODULES],
            "objectives": list(raw.get("objectives", [])),
            "intro": str(raw.get("intro", "")).strip(),
            "blocks": blocks, "mcqs": mcqs,
        })
        stats.setdefault("bad_modules", []).extend(
            f"{slug}: {m}" for m in raw.get("modules", []) if m not in MODULES)
    pages.sort(key=lambda p: p["sort"])
    return pages, flows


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
    """The exam layer in content/concepts.json and content/concepts/*.json: per
    skill, one concept for each study-guide objective, the anti-patterns with
    why each fails and the fix, and the exact names to memorise; per domain, a
    summary and the last-hour review lines. `guide` holds only how many
    objectives each skill has ([0, N]: no knowledge items, N skills, refs
    "1.1.s1" …), never their text, so the build can prove that every objective
    has a concept. Empty dict when the file is missing.
    """
    f = CONTENT / "concepts.json"
    if not f.exists():
        return {}
    raw = json.loads(f.read_text(encoding="utf-8"))
    # Each domain's tasks may live in their own file (content/concepts/d1.json, …).
    merged = dict(raw.get("tasks", {}))
    raw_domains = dict(raw.get("domains", {}))
    for part in sorted((CONTENT / "concepts").glob("*.json")) if (CONTENT / "concepts").is_dir() else []:
        got = json.loads(part.read_text(encoding="utf-8"))
        merged.update(got.get("tasks", {}))
        raw_domains.update(got.get("domains", {}))
    tasks = {}
    for slug, t in merged.items():
        tasks[slug] = {
            "concepts": [{"ref": str(c["ref"]), "text": str(c["text"]).strip(), "to": str(c["to"]).strip()}
                         for c in t.get("concepts", [])],
            "antipatterns": [{k: str(a[k]).strip() for k in ("mistake", "why", "fix", "to")}
                             for a in t.get("antipatterns", [])],
            "exact": [{"name": str(e["name"]).strip(), "note": str(e["note"]).strip()} for e in t.get("exact", [])],
        }
    domains = {int(d): {"summary": str(v.get("summary", "")).strip(),
                        "lastHour": [str(x).strip() for x in v.get("lastHour", [])]}
               for d, v in raw_domains.items()}
    return {"guide": {k: list(v) for k, v in raw.get("guide", {}).items()}, "domains": domains, "tasks": tasks}


def concept_warnings(concepts: dict, slugs: set[str]) -> tuple[list[str], dict]:
    """Problems in content/concepts.json, and the counts the build prints.

    Every guide item (`guide`: {"1.1": [k, s]}) needs exactly one concept with
    its ref ("1.1.k2"), every task at least two anti-patterns, and every link a
    real page (`#step-n` anchors are checked by the build once pages render).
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


# ------------------------------------------------------------ MCQ cards
#
# Every multiple-choice question is written as structured JSON in its page
# (`{"mcq": {...}}`). load_pages() lays it out as plain blocks (so the page
# JSON and the assistant read the question as text) and records an MCQ dict
# that says which blocks the card replaces; render_mcq() in build_site.py draws
# the card. The practice assessments build the same dicts (_synthetic).

# How many responses a multiple-response item asks for: "(Select 2.)", "Select two", "Choose 2".
MCQ_SELECT = re.compile(r"\b(?:select|choose)\s+(\d|two|three|four)\b", re.I)
NUMBER_WORDS = {"two": 2, "three": 3, "four": 4}


def mcq_select(m: dict) -> int | None:
    """The number of responses the question says to select ("Select 2"), from
    its text or its title; None when it doesn't say."""
    for ln in [*m["stem"], m["title"]]:
        hit = MCQ_SELECT.search(ln)
        if hit:
            word = hit.group(1).lower()
            return int(word) if word.isdigit() else NUMBER_WORDS[word]
    return None


def mcq_warnings(slug: str, blocks: list[dict], mcqs: list[dict]) -> list[str]:
    """Answers that name no option, cards with no explanation, and
    multiple-response items whose question and answer disagree on how many to
    select or whose correct options lack their own reason."""
    warnings: list[str] = []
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
# content/assessments/ holds five practice exams of 50 questions each: five of
# the six case studies, 10 questions under each, at the study guide's domain
# weights. Every question is one of two kinds, and none is used twice across
# the five:
#
# - {"ref": "task-1-5#2", "domain", "task", "check"}: card 2 of that study
#   page. `check` is the card's title (or the first 60 characters of its
#   question), so an edit that renumbers cards shows up as a warning instead
#   of a silently different question.
# - a new question written for the assessment: {"id", "domain", "task", "title",
#   "setup", "stem", "options": [{"letter", "text", "why"}], "answers", "why"},
#   plus "select": 2 for a multiple-response item. setup and why lines are text,
#   or {"code": [lines]} / {"table": [[cells]]} for a block.
# - {"todo": true, "id", "domain", "task"}: a slot still to be written. A form
#   with any left is pending: it gets no page.
#
# Each item becomes an MCQ dict shaped like a page card's plus the blocks
# its indices point into (the source page's, or synthetic ones), so the site
# draws every question with the same render_mcq() as on the content pages.

ASSESS_DIR = CONTENT / "assessments"
ASSESS_QUOTA = {1: 14, 2: 12, 3: 9, 4: 6, 5: 9}  # items per domain in one 50-item form (study-guide weights)
ASSESS_PER_SCENARIO = 10
ASSESS_SCENARIOS = 5  # scenarios per form, out of the six
ASSESS_DROP = re.compile(r"^\s*Difficulty:\s.*\bDomain:", re.I)  # setup lines left out of an assessment card
DOMAINS = {
    1: "Core networking infrastructure",
    2: "Connectivity services",
    3: "Application delivery services",
    4: "Private access to Azure services",
    5: "Network security services",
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
        "options": [{"letter": o["letter"], "text": o["text"],
                     "why": [o["why"]] if isinstance(o.get("why"), str) else list(o.get("why", []))}
                    for o in q["options"]],
        "stem": [q["stem"]] if isinstance(q["stem"], str) else list(q["stem"]),
        "title": q.get("title", ""), "select": q.get("select"),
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
    return m, pages[slug]["blocks"]


def _card_check(m: dict) -> str:
    return m["title"] or " ".join(m["stem"])[:60]


def load_assessments(pages: list[dict], mcqs: dict[str, list[dict]]) -> tuple[list[dict], list[str], dict]:
    """The practice assessments, each a list of scenarios of resolved items.

    `pages` are the content pages (collect()), `mcqs` their find_mcqs() cards
    by slug. Returns (forms, warnings, stats). A form is {"slug", "n", "title",
    "scenarios": [{"id", "title", "intro", "page", "items"}], "pending"}; an
    item is {"kind" (site / guide / new), "domain", "task", "scenario", "ref",
    "m", "blocks", "label", "href"}. Forms with "todo" slots left are returned
    with pending > 0 and no items rendered.
    """
    warnings: list[str] = []
    stats: dict = {"site": 0, "new": 0, "pending": 0, "repeats": 0}
    if not ASSESS_DIR.is_dir():
        return [], warnings, stats
    by_slug = {p["slug"]: p for p in pages}
    scen = json.loads((ASSESS_DIR / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    seen: dict[str, str] = {}
    forms: list[dict] = []
    for path in sorted(ASSESS_DIR.glob("assessment-*.json"), key=lambda p: int(re.sub(r"\D", "", p.stem))):
        spec = json.loads(path.read_text(encoding="utf-8"))
        n = int(re.sub(r"\D", "", path.stem))
        form = {"slug": path.stem, "n": n, "title": spec.get("title", f"Practice Assessment {n}"),
                "scenarios": [], "pending": 0}
        for sc in spec["scenarios"]:
            sid = str(sc["id"])
            s_items = []
            if len(sc["items"]) != ASSESS_PER_SCENARIO:
                warnings.append(f"{path.stem} scenario {sid}: {len(sc['items'])} items, not {ASSESS_PER_SCENARIO}")
            for raw in sc["items"]:
                key = raw.get("ref") or raw.get("id", "?")
                if key in seen:
                    stats["repeats"] += 1
                    warnings.append(f"{path.stem}: {key} is also in {seen[key]}")
                seen[key] = path.stem
                if raw.get("todo"):
                    form["pending"] += 1
                    continue
                item = {"scenario": int(sid), "ref": key, "href": None}
                if "ref" in raw:
                    got = _site_card(raw["ref"], by_slug, mcqs)
                    if got is None:
                        warnings.append(f"{path.stem}: {raw['ref']} names no card")
                        continue
                    item["m"], item["blocks"] = got
                    if raw.get("check") and _card_check(mcqs[raw["ref"].split("#")[0]][int(raw["ref"].split("#")[1]) - 1]) != raw["check"]:
                        warnings.append(f"{path.stem}: {raw['ref']} is now {_card_check(item['m'])[:50]!r}, "
                                        f"not {raw['check'][:50]!r} (cards renumbered?)")
                    slug, _, k = raw["ref"].partition("#")
                    p = by_slug[slug]
                    item.update(kind="site", domain=raw["domain"], task=raw["task"],
                                label=f'{p["serial"]}, Question {k}', href=f"{slug}.html#mcq-{k}-question")
                    if slug.startswith("task-") and slug[5:].replace("-", ".") != raw["task"]:
                        warnings.append(f"{path.stem}: {raw['ref']} tagged task {raw['task']}")
                    stats["site"] += 1
                else:
                    item["m"], item["blocks"] = _synthetic(raw)
                    item.update(kind="new", domain=raw["domain"], task=raw["task"],
                                label="Written for this assessment")
                    warnings.extend(_new_warnings(path.stem, raw, item["m"]))
                    stats["new"] += 1
                s_items.append(item)
            info = scen.get(sid, {})
            form["scenarios"].append({"id": int(sid), "title": info.get("title", f"Scenario {sid}"),
                                      "intro": info.get("intro", ""), "page": info.get("page"),
                                      "items": s_items})
        stats["pending"] += form["pending"]
        if not form["pending"]:
            warnings.extend(_form_warnings(form))
        forms.append(form)
    # Every study-page card belongs in exactly one assessment, once all five are written.
    if forms and not stats["pending"]:
        unused = [f"{s}#{k}" for s, cards in mcqs.items() for k in range(1, len(cards) + 1) if f"{s}#{k}" not in seen]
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


def _form_warnings(form: dict) -> list[str]:
    """Blueprint checks for a finished assessment."""
    out = []
    dom = Counter(it["domain"] for s in form["scenarios"] for it in s["items"])
    for d, want in ASSESS_QUOTA.items():
        if dom[d] != want:
            out.append(f"{form['slug']}: domain {d} has {dom[d]} items, the blueprint wants {want}")
    if len(form["scenarios"]) != ASSESS_SCENARIOS:
        out.append(f"{form['slug']}: {len(form['scenarios'])} scenarios, not {ASSESS_SCENARIOS}")
    return out
