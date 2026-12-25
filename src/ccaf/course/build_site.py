"""Read the CCAF course guide: its lectures (guide_parse.py, from the Word
document), each with the names of its sample files (samples/).

Nothing is published from here: ../course_merge.py loads `collect()` and
decides which lectures the CCAF code pages use (src/ccaf-live/build_live.py
puts their samples in each domain project's course/ folder).
"""

from __future__ import annotations

import re
from pathlib import Path

from guide_parse import DOC, parse

HERE = Path(__file__).parent
SAMPLES = HERE / "samples"

# samples/1A/1A.01.py, samples/2B/2B.03-client.ts: the lecture ref leads the name.
SAMPLE_NAME = re.compile(r"^(?P<ref>[0-9A-Za-z]+\.\d{2})(?=[-.])")


def find_samples() -> dict[str, list[Path]]:
    """Lecture ref -> its sample files, the plain <ref>.<ext> first, then the <ref>-<name> ones by name."""
    found: dict[str, list[Path]] = {}
    if not SAMPLES.is_dir():
        return found
    for f in sorted(SAMPLES.rglob("*")):
        if not f.is_file() or f.name.startswith(".") or f.name.lower() == "readme.md":
            continue
        m = SAMPLE_NAME.match(f.name)
        if m:
            found.setdefault(m.group("ref").upper(), []).append(f)
    for files in found.values():
        files.sort(key=lambda f: (f.name[len(SAMPLE_NAME.match(f.name)[0])] != ".", f.name.lower()))
    return found


def collect() -> list[dict]:
    """The course guide's pages; each lecture block gets `samples`, its files' paths under samples/."""
    pages = parse(HERE / DOC)["pages"]
    samples = find_samples()
    for p in pages:
        for b in p["blocks"]:
            if b["kind"] == "lecture":
                b["samples"] = [f.relative_to(SAMPLES).as_posix() for f in samples.get(b["ref"].upper(), [])]
    return pages
