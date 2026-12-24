"""The 200 pretend pull requests: a parcel company moves its price lists from spreadsheets into Python.

Five price lists for each of 40 countries, one pull request and one file for each list. Most files are short. The
freight list of a large country has a function for every postal area, so twelve files are long. Three pull requests
delete a file. In your own repository, `gh pr list` and `git show <commit>:<file>` give you the real ones."""

from __future__ import annotations

from dataclasses import dataclass

LISTS = ("letters", "parcels", "express", "freight", "returns")
COUNTRIES = ("Australia Austria Belgium Brazil Bulgaria Canada Chile Croatia Cyprus Denmark Estonia Finland France Germany "
             "Greece Hungary Iceland India Ireland Italy Japan Latvia Lithuania Luxembourg Malta Mexico Morocco Norway "
             "Peru Poland Portugal Romania Serbia Slovakia Slovenia Spain Sweden Switzerland Tunisia Turkey").split()
LARGE = {"Australia": 96, "Brazil": 97, "Canada": 92, "France": 95, "Germany": 95, "India": 99, "Italy": 96, "Japan": 97,
         "Mexico": 98, "Poland": 93, "Spain": 94, "Turkey": 91}  # country: postal areas in its freight list
STOPPED = {("letters", "Iceland"), ("express", "Malta"), ("returns", "Tunisia")}  # no longer offered: the file goes

TOP = '''"""Prices for {name} in {country}. One function for each postal area of the price list."""

from decimal import Decimal

FUEL = Decimal("{fuel}")
MAX_KG = {max_kg}


def _price(kg: float, base: str, per_kg: str) -> Decimal:
    """The base price and the price for the weight, with the fuel surcharge, to the cent."""
    if not 0 < kg <= MAX_KG:
        raise ValueError(f"{{kg}} kg: we carry more than 0 and up to {{MAX_KG}} kg")
    return ((Decimal(base) + Decimal(per_kg) * Decimal(str(kg))) * FUEL).quantize(Decimal("0.01"))
'''
AREA = '''

def area_{n:02}(kg: float) -> Decimal:
    """Postal area {n:02}."""
    price = _price(kg, "{base}", "{per_kg}")
    if kg > {heavy}:
        price += Decimal("{extra}")  # heavy
    return price
'''


@dataclass(frozen=True)
class Pull:
    number: int
    title: str
    path: str  # the one file it changes
    source: str  # that file with the change; "" when the pull request deletes it


def price_list(name: str, country: str, areas: int) -> str:
    """One file: the same top, then a function for each postal area with its own numbers."""
    k, max_kg = LISTS.index(name) + len(country), {"letters": 2, "freight": 900}.get(name, 30)
    text = TOP.format(name=name, country=country, fuel=f"1.{8 + k % 7:02}", max_kg=max_kg)
    for n in range(1, areas + 1):
        text += AREA.format(n=n, base=f"{3 + k + n * 7 % 23}.{n * 35 % 100:02}", per_kg=f"0.{11 + n * 13 % 80}",
                            heavy=max_kg // 2, extra=f"{4 + n % 9}.50")
    return text


def backlog() -> list[Pull]:
    """1001 to 1200: country by country, five price lists each."""
    pulls = []
    for i, country in enumerate(COUNTRIES):
        for k, name in enumerate(LISTS):
            gone = (name, country) in STOPPED
            areas = LARGE.get(country, 0) if name == "freight" else 0
            source = "" if gone else price_list(name, country, areas or 3 + (i + k) % 8)
            pulls.append(Pull(1001 + len(pulls), f"{'Stop' if gone else 'Add'} {name} in {country}",
                              f"prices/{country.lower()}_{name}.py", source))
    return pulls
