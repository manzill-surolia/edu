"""
Pretend sources about other banks: a rate portal, a library of market studies, and a register. Everything is made up.

Each one fails in its own words, as the systems of three companies do: a number, a code, a line of XML, or no answer at all.
Nothing here turns them into one form. TROUBLE plans what goes wrong, CALLS keeps every call, reset() starts over.
"""

from __future__ import annotations

import re

OFFERS = [
    {"bank": "Hillcrest Bank", "product": "savings account", "rate": 3.4, "since": "2026-04-01"},
    {"bank": "Oakfield Savings", "product": "savings account", "rate": 2.6, "since": "2026-02-15"},
    {"bank": "Pinewater Bank", "product": "savings account", "rate": 2.3, "since": "2025-11-03"},
    {"bank": "Pinewater Bank", "product": "checking account", "rate": 0.2, "since": "2025-11-03"},
]
OPERATORS = '<>=:"*()|&'

# A study has chapters: title, size in tokens, and a line that stands for the whole text.
STUDIES = {"MS-26": {
    "1": ("Method", 22_000, "40 banks answered between January and March 2026."),
    "2": ("Personal loans", 52_000, "A personal loan over 60 months costs 7.2% to 9.4% a year. The median is 8.1%."),
    "3": ("Car loans", 48_000, "A car loan over 60 months costs 5.9% to 7.8% a year. The median is 6.8%."),
    "4": ("Renovation loans", 61_000, "A renovation loan over 60 months costs 6.4% to 8.3% a year. The median is 7.3%."),
    "5": ("Credit cards", 38_000, "A credit card costs 17.9% to 24.9% a year."),
    "6": ("Tables", 24_000, "All rates, by state."),
}}

REGISTER = {"banks": [{"name": "Hillcrest Bank", "since": 1931}, {"name": "Pinewater Bank", "since": 1988}],
            "credit unions": [{"name": "Foothill Credit Union", "savings_rate": 3.1}]}
OUR_KEY = "RB-READ"
KEY_MAY_READ = {"banks"}

PORTAL_DOWN = {503: {"http": 503, "text": "service unavailable"}, 429: {"http": 429, "text": "too many requests", "retry_after": 30}}
TROUBLE: dict = {"portal": [], "slow": set()}  # the portal's next answers (503, 429), and the chapters that never arrive
CALLS: list[str] = []


def reset() -> None:
    TROUBLE["portal"], TROUBLE["slow"] = [], set()
    CALLS.clear()


def portal(query: str) -> dict:
    """Search the offers. An offer fits when the query names its product."""
    CALLS.append(f"portal {query}")
    if TROUBLE["portal"]:
        return dict(PORTAL_DOWN[TROUBLE["portal"].pop(0)])
    if wrong := [sign for sign in query if sign in OPERATORS]:
        return {"http": 400, "text": f"operator {wrong[0]} is not supported"}
    words = re.findall(r"[a-z]+", query.casefold())
    return {"http": 200, "hits": [dict(offer) for offer in OFFERS if offer["product"].split()[0] in words]}


def contents(study: str) -> dict[str, str]:
    """The chapters of a study: number -> title."""
    return {number: title for number, (title, _, _) in STUDIES.get(study, {}).items()}


def tokens(study: str, chapter: str) -> int:
    """How long a text is. The library knows it without sending the text. 0 for a text that doesn't exist."""
    return sum(size for number, (_, size, _) in STUDIES.get(study, {}).items() if chapter in (number, "all"))


def library(study: str, chapter: str) -> dict:
    """Send one chapter, or "all"."""
    CALLS.append(f"library {study} {chapter}")
    if (study, chapter) in TROUBLE["slow"]:
        raise TimeoutError("no answer within 30 seconds")
    if study not in STUDIES:
        return {"error_code": "NOT_FOUND", "detail": f"no study {study}, on file: {', '.join(STUDIES)}"}
    if not tokens(study, chapter):
        return {"error_code": "NOT_FOUND", "detail": f"no chapter {chapter} in {study}, it has 1 to {len(STUDIES[study])}"}
    found = [(title, text) for number, (title, _, text) in STUDIES[study].items() if chapter in (number, "all")]
    return {"study": study, "chapter": chapter, "chapters_in_study": len(STUDIES[study]), "tokens": tokens(study, chapter),
            "text": "\n".join(f"{title}: {text}" for title, text in found)}


def register(table: str) -> list[dict] | str:
    """Read one table. A fault comes as a line of XML."""
    CALLS.append(f"register {table}")
    if table not in REGISTER:
        return f'<fault code="TABLE-1">no table {table}, there are: {", ".join(REGISTER)}</fault>'
    if table not in KEY_MAY_READ:
        return f'<fault code="AUTH-7">key {OUR_KEY} may not read the table {table}</fault>'
    return [dict(row) for row in REGISTER[table]]
