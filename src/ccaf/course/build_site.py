"""Read the CCAF course guide: its lectures (guide_parse.py, from the Word
document) with each lecture's sample files and explainer (samples/) after it.

Nothing is published from here: ../course_merge.py loads `collect()` and
decides which lectures the CCAF code pages show (src/ccaf-live/build_live.py
puts their samples in each domain project's course/ folder).
"""

from __future__ import annotations

import ast
import inspect
import re
from pathlib import Path

from guide_parse import DOC, parse

HERE = Path(__file__).parent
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
# Files whose header comment is a run of # lines (header_text).
HASH_COMMENTS = {".yml", ".yaml", ".toml", ".sh", ".ps1"}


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
