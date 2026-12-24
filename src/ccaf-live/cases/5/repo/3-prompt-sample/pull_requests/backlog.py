"""The 200 pretend pull requests: five fixes for each of 40 clients, and none of them has a test.

Every client has its own copy of billing/, with its own limits, office and words. This project keeps one copy, and the
code here makes the others from it: `before` is a file of billing/ as it is, `after` is the same file with the change.
In your own repository, `gh pr list` and `gh pr diff` give you the real ones."""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path

BILLING = Path(__file__).resolve().parents[1] / "billing"

CLIENTS = ("Acorn Alder Aspen Birch Bracken Briar Cedar Clover Cypress Elder Elm Fern Fir Gorse Hawthorn Hazel Heather "
           "Holly Hop Ivy Juniper Larch Laurel Lilac Linden Maple Mint Moss Myrtle Oak Olive Pine Poplar Reed Rowan "
           "Sage Sorrel Spruce Willow Yew").split()

# area: the function, the title, the values the clients use in turn, and the lines that change. VALUE is the client's own.
FIXES = {
    "login": ("login", "lock the account after VALUE wrong tries", ("3", "5", "4"), [
        ("    if password ==",
         '    if user.wrong_tries >= VALUE:\n        raise PermissionError(f"{user.email} is locked")\n    if password =='),
    ]),
    "refunds": ("refund", "round refunds to VALUE decimals", ("2", "2", "0"), [
        ("invoice.amount * Decimal(share)", "round(invoice.amount * Decimal(share), VALUE)"),
    ]),
    "payments": ("pay", "refuse a second payment", ("",), [
        ('    invoice.status = "paid"',
         '    if invoice.status == "paid":\n        raise ValueError(f"{invoice.id} is paid already")\n    invoice.status = "paid"'),
    ]),
    "reports": ("orders_of_day", "report by the day of the office, UTCVALUE", ("-5", "+0", "+9", "+2"), [
        ("from billing.records import Order\n",
         "from datetime import timedelta, timezone\n\nfrom billing.records import Order\n\nOFFICE = timezone(timedelta(hours=VALUE))\n"),
        ("order.created_at.date()", "order.created_at.astimezone(OFFICE).date()"),
    ]),
    "journal": ("book", 'book a negative amount as a "VALUE"', ("refund", "credit", "reversal"), [
        ('kind = "sale"', 'kind = "VALUE" if invoice.amount < 0 else "sale"'),
    ]),
}


@dataclass(frozen=True)
class Pull:
    number: int
    area: str  # also the name of the file: billing/<area>.py
    function: str  # the function that changes
    title: str
    before: str  # the file without the pull request
    after: str  # the file with it

    @property
    def diff(self) -> str:
        path = f"billing/{self.area}.py"
        return "\n".join(difflib.unified_diff(self.before.splitlines(), self.after.splitlines(), f"a/{path}", f"b/{path}", lineterm="", n=30))


def backlog() -> list[Pull]:
    """1001 to 1200, in the order the team made them: one fix after the other, each for all clients."""
    pulls = []
    for area, (function, title, values, changes) in FIXES.items():
        before = (BILLING / f"{area}.py").read_text(encoding="utf-8")
        for i, client in enumerate(CLIENTS):
            value, after = values[i % len(values)], before
            for old, new in changes:
                after = after.replace(old, new.replace("VALUE", value))
            pulls.append(Pull(1001 + len(pulls), area, function, f"{client}: {title.replace('VALUE', value)}", before, after))
    return pulls
