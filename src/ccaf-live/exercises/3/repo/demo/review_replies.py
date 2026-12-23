"""For review/routing.py: a scripted Claude with two planted weak spots."""

from claude_env import reply, tool_use
from schemas.with_confidence import SCORED


def replies(papers: list[dict], often: int) -> list:
    """Narrative papers often get the number of people who signed up, with HIGH confidence, and some table papers get
    the wrong month, with LOW confidence. `often` is how many of the ten narrative papers go wrong."""
    out = []
    for paper in papers:
        i = int(paper["id"][-3:])
        nth = i // 4 % 10  # position among the ten papers of this type
        found = dict(paper["gold"])
        sure = {f: round(0.99 - (i % 5) / 100, 2) for f in SCORED}
        if paper["kind"] == "narrative" and nth < often:
            found["sample_size"] += 5 + (i * 7) % 30  # the people who left, counted in
        if paper["kind"] == "table" and nth < 2:
            year, month = found["published"].split("-")
            found["published"], sure["published"] = f"{year}-{int(month) % 12 + 1:02d}", 0.55
        out.append(reply("tool_use", tool_use(f"t{i}", "record_study", {**found, "confidence": sure})))
    return out
