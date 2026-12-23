"""
Writes a copy of the shop into out/, so that its own tests can run with Node.js (22 or newer).

  python -m session.save_copy direct     the shop after the edit without a plan
  python -m session.save_copy phase-1    the shop after phase 1 of the plan

Then, in the new folder: npm install, npm test. session/migrate.py --live saves what real Claude wrote the same way.
"""

from __future__ import annotations

import sys

from choose.survey import PROJECT, load_shop


def save(shop: dict[str, str], name: str) -> str:
    """Write the files to out/<name>/ and return that path. What an earlier run left there is replaced."""
    folder = PROJECT / "out" / name
    for old in folder.rglob("*.js"):
        if "node_modules" not in old.parts:
            old.unlink()
    for path, text in shop.items():
        file = folder / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return f"out/{name}"


def main() -> None:
    from demo.migration_session import files_in

    names = [arg for arg in sys.argv[1:] if arg in ("direct", "phase-1")]
    if not names:
        sys.exit("Say which one: python -m session.save_copy direct, or phase-1")
    for name in names:
        print(f"{save(load_shop() | files_in(name), name)} is written. In that folder: npm install, then npm test")


if __name__ == "__main__":
    main()
