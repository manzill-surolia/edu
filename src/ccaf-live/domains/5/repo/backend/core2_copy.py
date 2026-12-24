"""
A copy of CORE2's code for one exploration, what the developers change in it at night, and a check with the code itself.

backend/core2/ is the bank's old system as Python files. Nobody explores that folder itself: copy_to() makes a copy, so a
change never reaches the original. replay() lets the copy decide about SO-15 again. That is how a run shows whether an
explanation is true, whatever Claude has written.
"""

from __future__ import annotations

import importlib
import shutil
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "core2"
CAUSE = ("orders/double.py", "migrations/m0031_match_key.py", "migrations/m0033_app_keys.py")  # only checks use this
RENT = {"account": "A-3310", "payee": "Alder Court Homes", "payee_account": "A-9017", "amount": 145_000, "day": 1}

# What the developers did in the night after the first day: file -> (old text, new text)
AT_NIGHT = {
    "orders/double.py": (
        "The key was made for this check, so nothing else is compared.\"\"\"\n"
        "    for number, other in orders.items():\n        if other[\"match_key\"] == order[\"match_key\"]:",
        "It compares the four fields, because older orders have no real key.\"\"\"\n"
        "    fields = (\"account\", \"payee_account\", \"amount\", \"day\")\n"
        "    for number, other in orders.items():\n        if all(other[field] == order[field] for field in fields):"),
    "letters/confirm.py": ("within 14 days", "within 30 days"),
}


def copy_to(folder: Path) -> Path:
    """Copy the code into this folder. Returns the path of the copy. One that is there already stays as it is."""
    code = folder / "core2"
    if not code.is_dir():
        shutil.copytree(SOURCE, code, ignore=shutil.ignore_patterns("__pycache__", "*.md"))
    return code


def work_at_night(code: Path) -> list[str]:
    """Change the copy. A second call changes nothing."""
    for name, (old, new) in AT_NIGHT.items():
        text = (code / name).read_text(encoding="utf-8")
        (code / name).write_text(text.replace(old, new), encoding="utf-8")
    return [*AT_NIGHT]


def was_changed(code: Path) -> bool:
    return any(new in (code / name).read_text(encoding="utf-8") for name, (_, new) in AT_NIGHT.items())


def replay(code: Path) -> str:
    """What this code says to SO-15: SO-14 as it was made on March 4, the migrations since then, the call of March 27."""
    def forget() -> None:
        for name in [n for n in sys.modules if n == "core2" or n.startswith("core2.")]:
            del sys.modules[name]

    keep = sys.dont_write_bytecode
    sys.path.insert(0, str(code.parent))
    sys.dont_write_bytecode = True
    importlib.invalidate_caches()
    forget()
    try:
        phone, intake, store, runner = (importlib.import_module(f"core2.{name}") for name in
                                        ("desks.phone", "orders.intake", "orders.store", "migrations.runner"))
        store.ORDERS["SO-14"] = {**RENT, "made_at": "branch", "made_on": "2026-03-04"}
        runner.run(store.ORDERS, since="2026-03-04")
        try:
            return f"accepted as {phone.take_order(dict(RENT), '2026-03-27', agreed=True)}"
        except intake.Refused as no:
            return f"refused, {no}"
    finally:
        sys.path.remove(str(code.parent))
        sys.dont_write_bytecode = keep
        forget()
