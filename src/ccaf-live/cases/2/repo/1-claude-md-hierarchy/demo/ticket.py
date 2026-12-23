"""For audit/who_gets_it.py: one ticket, and the files Claude opens for it."""

from pathlib import Path

TICKET = "Show the join date on the user card"
OPENED = [
    "src/components/UserCard.tsx",
    "src/components/UserCard.test.tsx",
    "src/api/users.js",
    "src/api/users.spec.js",
]
SHORTCUT = Path(__file__).with_name("shortcut.md")
