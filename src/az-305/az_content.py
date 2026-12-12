"""Load and check the hand-written AZ-305 content in `content/`.

There are no workbooks. Every page is a JSON file under content/pages, written
in our own words. This module turns the files into page dicts that build_site.py
renders, and reports the problems the build prints:

- `content/skills.json`: the AZ-305 skills outline (objective names only) and
  the six prerequisite modules. It fixes the domains, the task ids and the
  skills each task page must cover.
- `content/pages/<id>.json`: one content page. A Foundations page (`F.1`), a
  task page (`2.1`) or a case study (`S3`). Its blocks hold headings, prose,
  lists, tables, callouts, annotated code and MCQs. Its explainer is inline.
- `content/journeys.json`: the site-wide workflows and their decision trees.
- `content/concepts.json`: the exam layer behind the cheat sheets and the Mindmap.
- `content/assessments/`: the practice exams.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
CONTENT = HERE / "content"
PAGES_DIR = CONTENT / "pages"
SKILLS = json.loads((CONTENT / "skills.json").read_text(encoding="utf-8"))
EXAM = SKILLS["exam"]
DOMAINS = {int(d): v["short"] for d, v in SKILLS["domains"].items()}
DOMAIN_NAMES = {int(d): v["name"] for d, v in SKILLS["domains"].items()}
DOMAIN_WEIGHTS = {int(d): v["weight"] for d, v in SKILLS["domains"].items()}
TASKS = SKILLS["tasks"]  # "2.1": {title, skills}
FOUNDATIONS = SKILLS["foundations"]  # "F.1": {title, module}

FOUND_GROUP = "Foundations"
CASE_GROUP = "Case Studies"

# A line made only of brackets, quotes and punctuation (`}`, `]`, `---`).
TRIVIAL = re.compile(r"""^[\s()\[\]{},;:'"`\-=_*#/<>|.!?+~^&%$@\\]*$""")
# A note that marks where a flow step happens: "Step 3: …" or "Steps 3-4: …".
STEP_MARK = re.compile(r"^Steps? (\d+)(?:\s*[–-]\s*(\d+))?:\s")

# Flow limits: short steps in at most 4 lanes of 1-6 steps.
MAX_LANES, MAX_STEPS, MAX_STEP_CHARS, MAX_LABEL = 4, 6, 42, 24
# Decision trees on the site-wide workflows.
MAX_QUESTION, MAX_OPTIONS, MAX_OPTION_NAME, MAX_WHEN, MAX_TRAP = 70, 4, 28, 110, 140
MAX_ASK, MAX_CODE_LINES, MAX_CODE_WIDTH = 90, 8, 64

# Code languages: the strip's display name and the comment marker that the
# code's own comments and the explanation lines use.
LANGS = {
    "bicep": ("Bicep", "//"), "bash": ("Azure CLI", "#"), "powershell": ("PowerShell", "#"),
    "kql": ("KQL", "//"), "json": ("JSON", "//"), "yaml": ("YAML", "#"), "text": ("Text", "#"),
}
CODE_LANGS = tuple(LANGS)


def task_slug(tid: str) -> str:
    """"F.1" -> found-1, "2.1" -> task-2-1, "S3" -> scenario-3."""
    if tid.startswith("F."):
        return "found-" + tid[2:]
    if tid.startswith("S"):
        return "scenario-" + tid[1:]
    return "task-" + tid.replace(".", "-")


def slug_id(slug: str) -> str:
    """The inverse of task_slug: task-2-1 -> "2.1"."""
    kind, _, num = slug.partition("-")
    if kind == "found":
        return "F." + num
    if kind == "scenario":
        return "S" + num
    return num.replace("-", ".")


# ------------------------------------------------------------------ code

def comment_spans(lines: list[str], lang: str) -> list[list[tuple[str, bool]]]:
    """Split each code line into (text, is_comment) runs.

    The comment starts at the language's marker when it sits at the start of
    the line or after whitespace, outside a string: `https://` and `a#b` stay
    code. Joining a line's runs gives back the exact line.
    """
    marker = LANGS.get(lang, ("", ""))[1]
    if lang in ("json", "text"):
        marker = ""  # JSON has no comments; plain text is all text
    out = []
    for line in lines:
        cut = -1
        quote = ""
        i = 0
        while marker and i < len(line):
            ch = line[i]
            if quote:
                if ch == "\\" and lang != "bicep":
                    i += 2
                    continue
                if ch == quote:
                    quote = ""
            elif ch in "'\"":
                quote = ch
            elif line.startswith(marker, i) and (i == 0 or line[i - 1] in " \t"):
                cut = i
                break
            i += 1
        if cut < 0:
            out.append([(line, False)])
        elif cut == 0:
            out.append([(line, True)])
        else:
            out.append([(line[:cut], False), (line[cut:], True)])
    return out


def needs_note(segs: list[tuple[str, bool]]) -> bool:
    """A code line that must be explained: not blank, not punctuation only,
    not already a comment."""
    text = "".join(t for t, _ in segs)
    if not text.strip() or TRIVIAL.match(text):
        return False
    return not all(c or not t.strip() for t, c in segs)


def note_steps(text: str) -> list[int]:
    """The flow steps a note marks ("Step 3: …" -> [3], "Steps 3-5: …" -> [3, 4, 5])."""
    m = STEP_MARK.match(text)
    if not m:
        return []
    a, z = int(m.group(1)), int(m.group(2) or m.group(1))
    return list(range(a, z + 1)) if a <= z else []


# ------------------------------------------------------------------ flows

def number_lanes(raw_lanes: list[dict]) -> tuple[list[dict], int]:
    """Lanes with their steps numbered 1..N in reading order, and N. A step is
    a string, or {text, to} where `to` is the page that teaches it."""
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
        lanes.append({"label": str(lane.get("label", "")).strip(), "loop": bool(lane.get("loop")), "steps": steps})
    return lanes, n


def flow_warnings(wid: str, w: dict) -> list[str]:
    """Shape problems in an explainer or a workflow's flow."""
    out: list[str] = []
    for key in ("title", "problem", "solution"):
        if not str(w.get(key, "")).strip():
            out.append(f"{wid}: explainer has no {key}")
    lanes = w["lanes"]
    if not 1 <= len(lanes) <= MAX_LANES:
        out.append(f"{wid}: {len(lanes)} lanes (keep it to 1-{MAX_LANES})")
    if len(lanes) > 1 and not all(lane["label"] for lane in lanes):
        out.append(f"{wid}: several lanes, so every lane needs a label")
    for lane in lanes:
        if len(lane["label"]) > MAX_LABEL or ":" in lane["label"]:
            out.append(f"{wid}: lane label {lane['label']!r} (<= {MAX_LABEL} chars, no colon)")
        if not 1 <= len(lane["steps"]) <= MAX_STEPS:
            out.append(f"{wid}: a lane has {len(lane['steps'])} steps (keep it to {MAX_STEPS})")
        for s in lane["steps"]:
            if not s["text"] or len(s["text"]) > MAX_STEP_CHARS:
                out.append(f"{wid}: step {s['n']} is empty or over {MAX_STEP_CHARS} chars: {s['text'][:50]!r}")
    return out


# ------------------------------------------------------------------ MCQs

MCQ_GIVEAWAY = re.compile(
    r"\b(?:discard\w*|hid(?:e|es|ing)|ignor\w+|skip\w*|hope|just|simply|randomly|manually|always|never|entirely)\b",
    re.I,
)
MCQ_MAX_RATIO = 1.35


def make_mcq(q: dict) -> tuple[dict, list[dict]]:
    """An authored question as the MCQ dict render_mcq() draws, plus the blocks
    its setup and Why panel point into.

    Options are {text, why} (letters are given in order, A-E) or {letter, text,
    why}. `why` on an option is a string or a list; `setup` and `why` items are
    a line, or {"code": [lines], "lang"} / {"table": [[cells]]}.
    """
    blocks: list[dict] = []

    def block(x) -> int:
        if isinstance(x, dict) and "code" in x:
            blocks.append({"kind": "code", "lines": list(x["code"]), "rows": [], "lang": x.get("lang", "text")})
        elif isinstance(x, dict) and "table" in x:
            blocks.append({"kind": "table", "lines": [], "rows": [list(r) for r in x["table"]]})
        else:
            blocks.append({"kind": "prose", "lines": [x] if isinstance(x, str) else list(x), "rows": []})
        return len(blocks) - 1

    setup = [block(x) for x in q.get("setup", [])]
    why = [("text", x) if isinstance(x, str) else ("block", block(x)) for x in q.get("why", [])]
    options = []
    for n, o in enumerate(q.get("options", [])):
        w = o.get("why", [])
        options.append({"letter": o.get("letter") or "ABCDE"[n], "text": str(o["text"]).strip(),
                        "why": [w] if isinstance(w, str) else list(w)})
    stem = q.get("stem", [])
    m = {
        "style": "standard", "answers": [str(a) for a in q.get("answers", [])], "hedge": "",
        "options": options, "stem": [stem] if isinstance(stem, str) else list(stem),
        "title": str(q.get("title", "")).strip(), "why": why, "setup": setup, "context": [],
        "context_cut": {}, "setup_lines": {}, "setup_out": [], "setup_ref": None, "marker_extra": [],
        "dropped": [], "id": q.get("id", ""), "task": str(q.get("task", "")),
    }
    m["select"] = len(m["answers"]) if len(m["answers"]) > 1 else None
    return m, blocks


def mcq_shape_warnings(at: str, q: dict, m: dict) -> list[str]:
    """The rules in content/mcq-style.md that a script can check."""
    out = []
    n = len(m["answers"])
    want = 5 if n > 1 else 4
    letters = [o["letter"] for o in m["options"]]
    if len(m["options"]) != want:
        out.append(f"{at}: {len(m['options'])} options (want {want})")
    if letters != list("ABCDE"[:len(letters)]):
        out.append(f"{at}: option letters out of order")
    if not n or any(a not in letters for a in m["answers"]) or len(set(m["answers"])) != n:
        out.append(f"{at}: answers {m['answers']} don't name distinct options")
    if not all(o["why"] for o in m["options"]):
        out.append(f"{at}: an option has no reason")
    last = re.sub(r"\s*\((?:pick|select|choose)[^)]*\)\s*$", "", m["stem"][-1] if m["stem"] else "", flags=re.I)
    if not last.rstrip().endswith("?"):
        out.append(f"{at}: the question doesn't end with '?'")
    if n > 1 and not re.search(r"\b(two|three|2|3)\b", " ".join(m["stem"]), re.I):
        out.append(f"{at}: a multiple-response question must say how many to pick")
    if not m["title"]:
        out.append(f"{at}: no title")
    return out


def mcq_balance(slug: str, mcqs: list[dict], stats: dict) -> list[str]:
    """Count the answer tells content/mcq-style.md rules out, and warn per card.

    Single-answer cards: letters, longest (correct option strictly the longest)
    and ratios (correct length / average wrong length). Multiple-response cards
    are counted apart in stats["multi"]. giveaways counts giveaway words in
    wrong options. Warns on a ratio over MCQ_MAX_RATIO, a giveaway word, and the
    third card in a row with the same answer.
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
        wrong = [v for letter, v in lens.items() if letter not in answers]
        if not wrong or len(right) != len(answers):
            continue
        avg_wrong = sum(wrong) / len(wrong)
        bucket.setdefault("ratios", []).append(sum(right) / len(right) / avg_wrong)
        bucket["longest"] = bucket.get("longest", 0) + (min(right) > max(wrong))
        top = max(right) / avg_wrong
        words = [f"{o['letter']} {w!r}" for o in m["options"] if o["letter"] not in answers
                 for w in MCQ_GIVEAWAY.findall(o["text"])]
        stats["giveaways"] = stats.get("giveaways", 0) + len(words)
        if top > MCQ_MAX_RATIO:
            warnings.append(f"{slug} question {k}: correct option is {top:.2f}x the average wrong option")
        if words:
            warnings.append(f"{slug} question {k}: giveaway word in a wrong option ({', '.join(words)})")
    return warnings


# ------------------------------------------------------------------ pages

def _lines(x) -> list[str]:
    return [x] if isinstance(x, str) else [str(v) for v in x]


def normalize_block(raw: dict, at: str, warn: list[str]) -> dict:
    """An authored block as the internal {kind, lines, rows, ...} dict."""
    if "h" in raw:
        return {"kind": "heading", "lines": [str(raw["h"]).strip()], "rows": [], "skill": raw.get("skill")}
    if "p" in raw:
        return {"kind": "prose", "lines": _lines(raw["p"]), "rows": []}
    if "ul" in raw or "ol" in raw:
        key = "ul" if "ul" in raw else "ol"
        return {"kind": "list", "lines": _lines(raw[key]), "rows": [], "ordered": key == "ol"}
    if "table" in raw:
        return {"kind": "table", "lines": [], "rows": [[str(c) for c in r] for r in raw["table"]]}
    for tone in ("exam", "tip", "warn"):
        if tone in raw:
            return {"kind": "callout", "lines": _lines(raw[tone]), "rows": [], "tone": tone}
    if "code" in raw:
        lang = raw.get("lang", "text")
        if lang not in LANGS:
            warn.append(f"{at}: code lang {lang!r} (use one of {', '.join(LANGS)})")
        b = {"kind": "code", "lines": _lines(raw["code"]), "rows": [], "lang": lang, "file": raw.get("file", "")}
        items = []
        for nt in raw.get("notes", []):
            lo, hi = int(nt["from"]), int(nt.get("to", nt["from"]))
            if not (1 <= lo <= hi <= len(b["lines"])) or not str(nt.get("text", "")).strip():
                warn.append(f"{at}: note {lo}-{hi} is outside the code or empty")
                continue
            items.append({"from": lo, "to": hi, "text": str(nt["text"]).strip()})
        items.sort(key=lambda x: (x["from"], x["to"]))
        if items or raw.get("summary"):
            b["notes"] = {"summary": str(raw.get("summary", "")).strip(),
                          "marker": LANGS.get(lang, ("", "#"))[1], "items": items}
        return b
    if "mcq" in raw:
        m, mblocks = make_mcq(raw["mcq"])
        return {"kind": "mcq", "lines": [], "rows": [], "mcq": m, "mblocks": mblocks, "raw": raw["mcq"]}
    warn.append(f"{at}: unknown block {sorted(raw)}")
    return {"kind": "prose", "lines": [json.dumps(raw)], "rows": []}


def load_pages(only: set[str] | None = None) -> tuple[list[dict], list[str], dict]:
    """Every content page in site order, the warnings, and coverage counts.
    `only` limits the load to those page ids (the writers' --only check)."""
    warn: list[str] = []
    stats = {"code": 0, "annotated": 0, "uncovered": 0, "mcq": 0, "multi": 0, "skills": 0, "skills_total": 0}
    pages: list[dict] = []
    for f in sorted(PAGES_DIR.glob("*.json")):
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            warn.append(f"{f.name}: not valid JSON ({e})")
            continue
        tid = str(raw.get("id", ""))
        if only and tid not in only:
            continue
        slug = task_slug(tid)
        if f.stem != tid:
            warn.append(f"{f.name}: id {tid!r} doesn't match the file name")
        if tid.startswith("F."):
            if tid not in FOUNDATIONS:
                warn.append(f"{f.name}: unknown foundations module {tid}")
                continue
            group, sort, serial = FOUND_GROUP, (0, int(tid[2:])), tid
            objectives = [str(x) for x in raw.get("objectives", [])]
            domain = 0
        elif tid.startswith("S"):
            group, sort, serial = CASE_GROUP, (5, int(tid[1:])), tid
            objectives = [str(x) for x in raw.get("objectives", [])]
            domain = 0
        elif tid in TASKS:
            d = int(tid.split(".")[0])
            group, sort, serial = f"Domain {d} · {DOMAINS[d]}", (d, int(tid.split(".")[1])), tid
            objectives = list(TASKS[tid]["skills"])
            domain = d
        else:
            warn.append(f"{f.name}: unknown id {tid!r}")
            continue
        blocks = [normalize_block(b, f"{slug} block {i + 1}", warn) for i, b in enumerate(raw.get("blocks", []))]
        # Explainer: numbered lanes, as the flows render them.
        workflows = []
        if raw.get("explainer"):
            w = raw["explainer"]
            lanes, n = number_lanes(w.get("lanes", []))
            spec = {"id": slug, "title": str(w.get("title", "")).strip(), "problem": str(w.get("problem", "")).strip(),
                    "solution": str(w.get("solution", "")).strip(), "lanes": lanes, "step_count": n}
            warn.extend(flow_warnings(slug, spec))
            workflows.append(spec)
        else:
            warn.append(f"{slug}: no explainer")
        # Code: every line that needs a note sits inside one.
        for b in blocks:
            if b["kind"] != "code":
                continue
            stats["code"] += 1
            notes = b.get("notes")
            if not notes or not notes["items"]:
                warn.append(f"{slug}: a {b['lang']} block ({b['lines'][0][:40]!r}) has no notes")
                continue
            stats["annotated"] += 1
            covered = {ln for it in notes["items"] for ln in range(it["from"], it["to"] + 1)}
            for i, segs in enumerate(comment_spans(b["lines"], b["lang"]), 1):
                if needs_note(segs) and i not in covered:
                    stats["uncovered"] += 1
                    warn.append(f"{slug}: line {i} of a {b['lang']} block has no note: {b['lines'][i - 1][:50]!r}")
        # Skills: every skill of a task page has a heading tagged with it.
        if tid in TASKS:
            tagged = Counter(b.get("skill") for b in blocks if b["kind"] == "heading" and b.get("skill"))
            for k in range(1, len(objectives) + 1):
                stats["skills_total"] += 1
                if tagged[k]:
                    stats["skills"] += 1
                else:
                    warn.append(f"{slug}: skill {k} ({objectives[k - 1][:50]!r}) has no heading tagged with it")
        # MCQs.
        mcqs = [b["mcq"] for b in blocks if b["kind"] == "mcq"]
        for k, b in enumerate([b for b in blocks if b["kind"] == "mcq"], 1):
            warn.extend(mcq_shape_warnings(f"{slug} question {k}", b["raw"], b["mcq"]))
        stats["mcq"] += len(mcqs)
        stats["multi"] += sum(1 for m in mcqs if len(m["answers"]) > 1)
        if len(mcqs) < 4:
            warn.append(f"{slug}: {len(mcqs)} MCQs (want at least 4)")
        if tid.startswith("S"):
            for k, m in enumerate(mcqs, 1):
                if m["task"] not in TASKS:
                    warn.append(f"{slug} question {k}: a case-study question needs \"task\" (an exam skill group such as 2.1)")
        if tid in TASKS and not any(len(m["answers"]) > 1 for m in mcqs):
            warn.append(f"{slug}: no multiple-response MCQ")
        sources = [{"title": str(s.get("title", "")), "url": str(s.get("url", ""))} for s in raw.get("sources", [])]
        if not sources:
            warn.append(f"{slug}: no sources")
        pages.append({
            "id": tid, "slug": slug, "serial": serial, "title": str(raw.get("title", "")).strip(),
            "summary": str(raw.get("summary", "")).strip(), "group": group, "sort": sort, "domain": domain,
            "objectives": objectives, "blocks": blocks, "workflows": workflows, "mcqs": mcqs, "sources": sources,
            "source": {"book": "content/pages", "sheet": f.name},
        })
    pages.sort(key=lambda p: p["sort"])
    for i, p in enumerate(pages, 1):
        p["index"] = i
    want = set() if only else {task_slug(t) for t in list(FOUNDATIONS) + list(TASKS)}
    for slug in sorted(want - {p["slug"] for p in pages}):
        warn.append(f"{slug}: page not written yet")
    return pages, warn, stats


# ------------------------------------------------------------------ site-wide workflows

def load_journeys() -> tuple[list[dict], dict[str, dict]]:
    """The site-wide workflows in page order and the decision trees by id."""
    f = CONTENT / "journeys.json"
    if not f.exists():
        return [], {}
    raw = json.loads(f.read_text(encoding="utf-8"))
    choices: dict[str, dict] = {}
    for cid, c in raw.get("choices", {}).items():
        raw_opts = list(c.get("steps", [])) + ([c["otherwise"]] if c.get("otherwise") else [])
        choices[cid] = {
            "id": cid, "domain": int(c.get("domain", 0)), "question": str(c.get("question", "")).strip(),
            "options": [{"name": str(o.get("name", "")).strip(), "when": str(o.get("when", "")).strip(),
                         "to": str(o.get("to", "")).strip().partition("#")[0],
                         "at": str(o.get("to", "")).strip().partition("#")[2], "ask": str(o.get("ask", "")).strip(),
                         "code": [str(x) for x in o.get("code", [])], "lang": str(o.get("lang", "")).strip()}
                        for o in raw_opts],
            "tree": True, "trap": str(c.get("trap", "")).strip(), "note": str(c.get("note", "")).strip(),
        }
    every = sorted(choices, key=lambda cid: choices[cid]["domain"])
    journeys = []
    for j in sorted(raw.get("journeys", []), key=lambda j: j.get("n", 0)):
        lanes, n = number_lanes(j.get("lanes", []))
        picked = j.get("choices", [])
        journeys.append({
            "n": int(j["n"]), "slug": f'workflow-{j["n"]}', "title": str(j.get("title", "")).strip(),
            "summary": str(j.get("summary", "")).strip(), "problem": str(j.get("problem", "")).strip(),
            "solution": str(j.get("solution", "")).strip(), "scenarios": list(j.get("scenarios", [])),
            "lanes": lanes, "step_count": n, "all_choices": picked == "all",
            "choices": list(every) if picked == "all" else list(picked),
        })
    return journeys, choices


def journey_warnings(journeys: list[dict], choices: dict[str, dict], slugs: set[str]) -> list[str]:
    """Shape and coverage problems in content/journeys.json. Every content page
    must be linked from a step, a decision answer or a workflow's `scenarios`."""
    warnings: list[str] = []
    linked: set[str] = set()
    used: set[str] = set()
    for j in journeys:
        wid = j["slug"]
        for key in ("title", "summary"):
            if not j[key]:
                warnings.append(f"{wid}: no {key}")
        if j["lanes"]:
            warnings.extend(flow_warnings(wid, j))
            for lane in j["lanes"]:
                for s in lane["steps"]:
                    if s.get("to") not in slugs:
                        warnings.append(f"{wid}: step {s['n']} links to unknown page {s.get('to')!r}")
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
        if c["domain"] not in DOMAINS and c["domain"] != 0:
            warnings.append(f"{cid}: domain {c['domain']} is not 0-4")
        if not c["question"] or len(c["question"]) > MAX_QUESTION or not c["question"].endswith("?"):
            warnings.append(f"{cid}: the question must end with ? and stay within {MAX_QUESTION} chars")
        if not 2 <= len(c["options"]) <= MAX_OPTIONS:
            warnings.append(f"{cid}: {len(c['options'])} answers (keep it to 2-{MAX_OPTIONS})")
        for k, o in enumerate(c["options"]):
            last = k == len(c["options"]) - 1
            if (o["ask"] or not last) and (not o["ask"].endswith("?") or len(o["ask"]) > MAX_ASK):
                warnings.append(f"{cid}: check {k + 1} must end with ? and stay within {MAX_ASK} chars")
            if not 2 <= len(o["code"]) <= MAX_CODE_LINES:
                warnings.append(f"{cid}: answer {o['name']!r} needs 2-{MAX_CODE_LINES} lines of code")
            if any(len(x) > MAX_CODE_WIDTH for x in o["code"]):
                warnings.append(f"{cid}: answer {o['name']!r} has a code line over {MAX_CODE_WIDTH} chars")
            if o["lang"] not in CODE_LANGS:
                warnings.append(f"{cid}: answer {o['name']!r} has lang {o['lang']!r}")
            if not o["name"] or len(o["name"]) > MAX_OPTION_NAME:
                warnings.append(f"{cid}: answer {o['name']!r} is empty or over {MAX_OPTION_NAME} chars")
            if not o["when"] or len(o["when"]) > MAX_WHEN:
                warnings.append(f"{cid}: answer {o['name']!r} needs a `when` of at most {MAX_WHEN} chars")
            if o["to"] not in slugs:
                warnings.append(f"{cid}: answer {o['name']!r} links to unknown page {o['to']!r}")
            else:
                linked.add(o["to"])
        if not c["trap"] or len(c["trap"]) > MAX_TRAP:
            warnings.append(f"{cid}: needs a trap of at most {MAX_TRAP} chars")
        if cid not in used:
            warnings.append(f"{cid}: no workflow's own list uses this decision")
    if journeys:
        for slug in sorted(slugs - linked):
            warnings.append(f"{slug}: no workflow step or decision links to this page")
    return warnings


# ------------------------------------------------------------------ concepts

def load_concepts() -> dict:
    """content/concepts.json: per page, one concept per exam skill (task pages,
    refs "2.1.s1"…) or 3+ key concepts (Foundations, refs "F.1.k1"…), the
    anti-patterns (mistake, why, fix) and the exact names to memorise; per
    domain (0 is Foundations), a summary and 6-8 last-hour lines."""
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
        }
    domains = {int(d): {"summary": str(v.get("summary", "")).strip(),
                        "lastHour": [str(x).strip() for x in v.get("lastHour", [])]}
               for d, v in raw.get("domains", {}).items()}
    return {"domains": domains, "tasks": tasks}


def concept_warnings(concepts: dict, slugs: set[str]) -> tuple[list[str], dict]:
    """Every exam skill has exactly one concept, every page at least two
    anti-patterns, every link a real page."""
    warnings: list[str] = []
    stats = {"tasks": 0, "items": 0, "covered": 0, "antipatterns": 0, "exact": 0, "found": 0}
    if not concepts:
        return warnings, stats
    for tid, t_spec in list(TASKS.items()) + [(k, None) for k in FOUNDATIONS]:
        slug = task_slug(tid)
        t = concepts["tasks"].get(slug)
        if not t:
            warnings.append(f"{slug}: no concepts")
            continue
        stats["tasks"] += 1
        refs = [c["ref"] for c in t["concepts"]]
        if t_spec:
            want = [f"{tid}.s{i}" for i in range(1, len(t_spec["skills"]) + 1)]
            stats["items"] += len(want)
            for r in want:
                if refs.count(r) == 1:
                    stats["covered"] += 1
                else:
                    warnings.append(f"{slug}: skill {r} has {refs.count(r)} concepts (want 1)")
            for r in sorted(set(refs) - set(want)):
                warnings.append(f"{slug}: unknown skill ref {r}")
        else:
            stats["found"] += len(refs)
            if len(refs) < 3:
                warnings.append(f"{slug}: {len(refs)} concepts (want at least 3)")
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
    for d in [0, *DOMAINS]:
        v = concepts["domains"].get(d)
        if not v or not v["summary"] or not 6 <= len(v["lastHour"]) <= 8:
            warnings.append(f"domain {d}: needs a summary and 6-8 last-hour lines")
    return warnings, stats


# ------------------------------------------------------------------ practice assessments
#
# content/assessments/assessment-N.json: {"title", "sections": [{"scenario":
# "S2" | null, "items": [...]}]}. A form has two case-study sections of
# ASSESS_PER_CASE questions and one general section, ASSESS_TOTAL in all, at the
# blueprint's domain weights (ASSESS_QUOTA). An item is
# - {"ref": "task-2-1#3"}: card 3 of that page (case-study cards also give "task");
# - a question written for the form: {"id", "task", "title", "setup", "stem",
#   "options", "answers", "why"} (make_mcq's shape);
# - {"todo": true, "id", "task"}: a slot still to write (the form is pending).
# No question appears twice across the forms.

ASSESS_DIR = CONTENT / "assessments"
ASSESS_QUOTA = {1: 14, 2: 11, 3: 9, 4: 16}  # 50 items: the midpoints of 25-30/20-25/15-20/30-35%
ASSESS_TOTAL = 50
ASSESS_PER_CASE = 7


def load_assessments(pages: list[dict]) -> tuple[list[dict], list[str], dict]:
    """The practice assessments with every item resolved to an MCQ dict."""
    warnings: list[str] = []
    stats: dict = {"site": 0, "new": 0, "pending": 0, "repeats": 0}
    if not ASSESS_DIR.is_dir():
        return [], warnings, stats
    by_slug = {p["slug"]: p for p in pages}
    seen: dict[str, str] = {}
    forms: list[dict] = []
    for path in sorted(ASSESS_DIR.glob("assessment-*.json"), key=lambda p: int(re.sub(r"\D", "", p.stem))):
        spec = json.loads(path.read_text(encoding="utf-8"))
        n = int(re.sub(r"\D", "", path.stem))
        form = {"slug": path.stem, "n": n, "title": spec.get("title", f"Practice Assessment {n}"),
                "sections": [], "pending": 0}
        for sec in spec.get("sections", []):
            sid = sec.get("scenario")
            page = by_slug.get(task_slug(sid)) if sid else None
            if sid and not page:
                warnings.append(f"{path.stem}: unknown case study {sid}")
            items = []
            for raw in sec.get("items", []):
                key = raw.get("ref") or raw.get("id", "?")
                if key in seen:
                    stats["repeats"] += 1
                    warnings.append(f"{path.stem}: {key} is also in {seen[key]}")
                seen[key] = path.stem
                if raw.get("todo"):
                    form["pending"] += 1
                    continue
                item: dict = {"ref": key, "href": None}
                if "ref" in raw:
                    slug, _, k = raw["ref"].partition("#")
                    p = by_slug.get(slug)
                    if not p or not k.isdigit() or not 1 <= int(k) <= len(p["mcqs"]):
                        warnings.append(f"{path.stem}: {raw['ref']} names no card")
                        continue
                    blk = [b for b in p["blocks"] if b["kind"] == "mcq"][int(k) - 1]
                    item["m"], item["blocks"] = dict(blk["mcq"]), blk["mblocks"]
                    task = raw.get("task") or blk["mcq"].get("task") or (p["id"] if p["id"] in TASKS else "")
                    item.update(kind="site", task=task, label=f'{p["serial"]}, Question {k}',
                                href=f"{slug}.html#mcq-{k}-question")
                    stats["site"] += 1
                else:
                    item["m"], item["blocks"] = make_mcq(raw)
                    task = str(raw.get("task", ""))
                    item.update(kind="new", task=task, label="Written for this assessment")
                    warnings.extend(mcq_shape_warnings(f"{path.stem} {key}", raw, item["m"]))
                    stats["new"] += 1
                if task not in TASKS:
                    warnings.append(f"{path.stem}: {key} has no exam task (got {task!r})")
                    continue
                item["domain"] = int(task.split(".")[0])
                items.append(item)
            form["sections"].append({
                "scenario": sid, "num": int(sid[1:]) if sid else 0,
                "title": page["title"] if page else "General questions",
                "intro": page["summary"] if page else "Standalone questions across all four domains.",
                "page": page["slug"] if page else None, "items": items,
            })
        stats["pending"] += form["pending"]
        if not form["pending"]:
            warnings.extend(_form_warnings(form))
        forms.append(form)
    return forms, warnings, stats


def _form_warnings(form: dict) -> list[str]:
    """Blueprint checks for a finished assessment."""
    out = []
    its = [it for s in form["sections"] for it in s["items"]]
    dom = Counter(it["domain"] for it in its)
    for d, want in ASSESS_QUOTA.items():
        if dom[d] != want:
            out.append(f"{form['slug']}: domain {d} has {dom[d]} items, the blueprint wants {want}")
    if len(its) != ASSESS_TOTAL:
        out.append(f"{form['slug']}: {len(its)} items, not {ASSESS_TOTAL}")
    cases = [s for s in form["sections"] if s["scenario"]]
    if len(cases) != 2 or any(len(s["items"]) != ASSESS_PER_CASE for s in cases):
        out.append(f"{form['slug']}: want 2 case-study sections of {ASSESS_PER_CASE} items")
    multi = sum(1 for it in its if len(it["m"]["answers"]) > 1)
    if multi != 5:
        out.append(f"{form['slug']}: {multi} multiple-response items (want 5)")
    return out
