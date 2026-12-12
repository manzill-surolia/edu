"""3C.04 · Authoring Agent Skills — 3 of 3: the bundled script

Save as .claude/skills/release-notes/scripts/collect.py. SKILL.md runs it as
`python ${CLAUDE_SKILL_DIR}/scripts/collect.py`, and ${CLAUDE_SKILL_DIR} keeps
the path right whatever folder Claude is working in.

Scripts make a skill deterministic where it should be: git does the
collecting and grouping, the same way every time, and Claude spends its turns
on the writing. The script prints JSON so Claude can read it reliably.

Run: python 3C.04-3-collect.py [since-tag]   (inside any git repository)
"""

# Standard library only: json for the output, re to parse commit subjects,
# subprocess to call git, sys for the optional tag argument.
import json
import re
import subprocess  # runs git and captures what it prints
import sys

# A Conventional Commits subject: type, optional (scope), optional ! for a
# breaking change, then the message, e.g. "feat(api)!: drop v1 invoices".
TYPE = re.compile(r"^(?P<type>\w+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?:\s*(?P<msg>.+)")


# Runs one git command and returns its output; check=True raises if git fails.
def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout.strip()


# Step 6: where the range starts: the tag the user named, else the latest tag,
# else the repository's first commit when there are no tags yet.
def since_ref(tag: str | None) -> str:
    if tag:
        return tag  # the user named a tag
    try:
        return git("describe", "--tags", "--abbrev=0")  # the most recent tag
    except subprocess.CalledProcessError:
        return git("rev-list", "--max-parents=0", "HEAD").splitlines()[0]  # root


# Collects the commits since the start and groups them by type. Breaking
# changes get their own "breaking" group, whatever their type.
def collect(tag: str | None) -> dict:
    start = since_ref(tag)  # Step 6
    # Step 7: one record per commit, merges left out. %x1f separates the fields
    # (hash, subject, body) and %x1e ends each record, so any text is safe.
    log = git("log", f"{start}..HEAD", "--no-merges",
              "--pretty=format:%h%x1f%s%x1f%b%x1e")
    groups: dict[str, list] = {}  # commit type -> its commits
    # Step 8: split the log into records, parse each subject and file it.
    for record in filter(None, (r.strip() for r in log.split("\x1e"))):
        sha, subject, body = (record.split("\x1f") + ["", ""])[:3]  # pad a missing body
        match = TYPE.match(subject)
        kind = match["type"].lower() if match else "other"  # no type prefix: "other"
        # A ! after the type, or BREAKING CHANGE in the body, marks it breaking.
        breaking = bool(match and match["bang"]) or "BREAKING CHANGE" in body
        groups.setdefault("breaking" if breaking else kind, []).append({
            "sha": sha,  # short hash
            "scope": match["scope"] if match else None,  # e.g. "api", or None
            "summary": match["msg"] if match else subject,  # message without prefix
        })
    # Step 9: the range used, the number of commits, and the groups.
    return {"range": f"{start}..HEAD", "count": sum(map(len, groups.values())),
            "groups": groups}


# The optional first argument is the tag to start from. The result is printed
# as JSON (Step 9), so Claude can read it reliably.
if __name__ == "__main__":
    print(json.dumps(collect(sys.argv[1] if len(sys.argv) > 1 else None), indent=2))
