"""For demo/four_requests.py: the Python that the scripted Claude writes. No program imports it to run it: refine/check.py gets
the text from the copy of the shop, as it would get the code of a real Claude.

WORDS are the versions after a message that only describes. The others come after examples, tests or answers."""

RECORD_WORDS = ['''\
def billing_record(customer):
    address = customer.get("address", {})
    return {
        "customer_id": customer.get("id"),
        "name": customer.get("full_name", "Unknown"),
        "since": customer["since"],
        "phone": customer.get("phone"),
        "street": address.get("street"),
    }
''', '''\
from datetime import datetime


def iso_date(text):
    for form in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, form).date().isoformat()
        except (TypeError, ValueError):
            pass
    return None


def billing_record(customer):
    address = customer.get("address") or {}
    return {
        "customer_id": customer.get("id"),
        "name": customer.get("full_name", "Unknown"),
        "since": iso_date(customer.get("since")),
        "phone": customer.get("phone"),
        "street": address.get("street"),
    }
''']
CLEAN_PHONE = '''"".join(c for c in customer.get("phone") or "" if c.isdigit()) or None'''
RECORD_WORDS.append(RECORD_WORDS[1].replace('customer.get("phone")', CLEAN_PHONE))
RECORD_BY_EXAMPLE = RECORD_WORDS[2].replace('"%d/%m/%Y", "%m/%d/%Y"', '"%m/%d/%Y"')

SLUG_WORDS = ['''\
def slug(title):
    return title.lower().replace(" ", "-")
''', '''\
import re


def slug(title):
    return re.sub(r"[^a-z0-9 -]", "", title.lower()).replace(" ", "-")
''']
SLUG_BY_TEST = ['''\
import re

NAMES = {"c++": "cplusplus", "c#": "csharp", "&": "and"}


def slug(title):
    text = title.lower()
    for name, word in NAMES.items():
        text = text.replace(name, word)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")
''', '''\
import re
import unicodedata

NAMES = {"c++": "cplusplus", "c#": "csharp", "&": "and"}


def slug(title):
    text = title.lower().replace("'", "")
    for name, word in NAMES.items():
        text = text.replace(name, word)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")
''']

# (old text, new text) in src/api/refunds/check.py
NO_CRASH = ('if not request["customer_id"].startswith("C-"):', 'if not (request["customer_id"] or "").startswith("C-"):')
COMPANY = (f"    {NO_CRASH[0]}", '    company = request["company_id"]\n    if not company and not (request["customer_id"] or "").startswith("C-"):')
WITH_TIME = [("from datetime import date\n", "from datetime import date, datetime\n"),
             ('date.fromisoformat(request["paid_on"])', 'datetime.fromisoformat(request["paid_on"].replace("Z", "+00:00")).date()')]
SUM = '    if Decimal(request["amount"]) != Decimal(request["net"]):'
TAX = (SUM, '''\
    owed = (Decimal(request["net"]) * (1 + Decimal(request["tax_rate"]))).quantize(Decimal("0.01"))
    if Decimal(request["amount"]) != owed:''')
TAX_BY_WHO = (SUM, '''\
    tax_rate = Decimal("0") if company else Decimal(request["tax_rate"])
    owed = (Decimal(request["net"]) * (1 + tax_rate)).quantize(Decimal("0.01"))
    if Decimal(request["amount"]) != owed:''')

CACHE_WORDS = '''\
class StockCache:
    """Keeps the number of copies of each book for an hour."""

    def __init__(self, load, clock):
        self.load, self.clock = load, clock
        self.known = {}

    async def copies(self, isbn):
        number, asked = self.known.get(isbn, (0, None))
        if asked is None or self.clock() - asked > 3600:
            number, asked = await self.load(isbn), self.clock()
            self.known[isbn] = number, asked
        return number
'''


def cache_from_the_answers(page_minutes: int, paying_seconds: int, told: bool) -> str:
    """The numbers and changed() come from what Kofi answered. Another answer gives another cache."""
    code = f'''\
PAGE = {page_minutes} * 60  # seconds: how old a number may be on a book page
PAYING = {paying_seconds}  # seconds: when a customer pays


class StockCache:
    """Keeps the number of copies of each book. Orders change it without a message, so no number is kept for long."""

    def __init__(self, load, clock):
        self.load, self.clock = load, clock
        self.known = {{}}  # isbn: (copies, when we asked the database)

    async def copies(self, isbn, paying=False):
        number, asked = self.known.get(isbn, (0, None))
        if asked is None or self.clock() - asked > (PAYING if paying else PAGE):
            number, asked = await self.load(isbn), self.clock()
            self.known[isbn] = number, asked
        return number
'''
    return code + ('''
    def changed(self, isbn):
        """The warehouse's webhook calls this after it has written the new number."""
        self.known.pop(isbn, None)
''' if told else "")
