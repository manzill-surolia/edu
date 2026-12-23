"""
The pretend public web: pages of an airline and a weather service, which the insurer doesn't own.

The addresses end in .example, a name that is kept free for examples, so none of them is a real site.
"""

from __future__ import annotations

from backend import store

PAGES = {
    "https://status.ternair.example/TA214": {
        "title": "Tern Air, flight TA214 on 2026-11-12",
        "text": "Planned departure 09:20. Left at 16:30, 7 hours 10 minutes late. Reason: strike at the destination airport."},
    "https://weather.example/porto/2026-11-12": {
        "title": "Weather in Porto on 2026-11-12",
        "text": "Dry all day, light wind, 14 to 19 degrees. No warnings."},
}


def page(url: str) -> dict:
    if url not in PAGES:
        raise LookupError(f"no page at {url}")
    store.READS.append(url)
    return {"url": url, **PAGES[url]}


def addresses(flight: str, place: str, date: str) -> list[str]:
    """The pages that belong to one event: the flight's status, and the weather in that city on that day."""
    city = place.lower().split()[0]
    return [url for url in PAGES if url.endswith((f"/{flight}", f"/{city}/{date}"))]
