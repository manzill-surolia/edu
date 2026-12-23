"""
C2.4 · The sentence's three requirements, looked at one by one

This is for the run without examples. Nobody has written down an exact result there, so the check is soft: the good
values have to come back, and a bad address has to be refused in any way at all. How it is refused is Claude's guess.
"""

from __future__ import annotations

from checks.run_code import call, plain


def says_no(got: object) -> bool:
    """Any sign that the address was refused: an error, no address, a False, or a filled field about errors."""
    if not isinstance(got, dict) or not got.get("email"):
        return True
    return any(value is False or ("error" in str(key).lower() and value) for key, value in got.items())


def look(function, cases: list[dict]) -> tuple[dict[str, bool], object]:
    """{requirement: is it met?}, and what came back for the bad address. The first two cases are enough for this."""
    good, bad = cases[0], cases[1]
    got, refused = call(function, good["input"]), call(function, bad["input"])
    want, values = good["output"], got if isinstance(got, dict) else {}
    met = {
        "dates": values.get("dateOfBirth") == want["dateOfBirth"],
        "spaces": all(values.get(k) == want[k] for k in ("name", "email")),
        "addresses": str(values.get("email", "")).strip() == want["email"] and says_no(refused),
    }
    return met, refused


def in_words(met: dict[str, bool]) -> str:
    return ", ".join(f"{what} {'ok' if ok else 'WRONG'}" for what, ok in met.items())


def shown(got: object) -> str:
    """What the function made of the bad address, on one line."""
    if not isinstance(got, dict):
        return plain(got)
    return plain({key: value for key, value in got.items() if key not in ("dateOfBirth", "name")})
