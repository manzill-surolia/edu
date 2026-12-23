"""
The research library behind the tools: five web pages and two city documents.

Every source here is INVENTED for this example (the cities, the institutes and the numbers), so don't quote it.
In a real system, search() would be the Agent SDK's built-in WebSearch tool or your own search API.
"""

from __future__ import annotations

import re

SOURCES = [
    {"kind": "web", "url": "https://example.org/street-trees-afternoon", "published": "2025-06-12",
     "title": "Street trees and afternoon air temperature", "publisher": "Northfield Climate Lab",
     "text": "In July 2024 we measured air temperature at 14:00 in 12 districts. Streets with 40% tree cover were "
             "1.6 °C cooler than streets with less than 10%. Sensors were 2 m above the pavement."},
    {"kind": "web", "url": "https://example.com/trees-city-average", "published": "2025-03-03",
     "title": "Street trees and the city-wide average temperature", "publisher": "Harbour University Urban Group",
     "text": "Using satellite and station data for July 2024, we estimate that raising tree cover from 10% to 40% "
             "lowers the city-wide air temperature by 0.7 °C, averaged over a full day."},
    {"kind": "web", "url": "https://example.org/cool-roofs-eastvale", "published": "2024-10-20",
     "title": "Reflective roofs in Eastvale: first-year results", "publisher": "Eastvale Housing Office",
     "text": "Reflective paint on 240 roofs lowered top-floor indoor temperature by 2.1 °C in August 2024. "
             "Street-level air temperature did not change measurably."},
    {"kind": "web", "url": "https://example.org/pale-pavement", "published": "2024-11-08",
     "title": "Pale pavement and shade sails: a street trial", "publisher": "Rivermouth Streets Department",
     "text": "The surface of pale pavement was 5 °C cooler at 15:00 in July 2024, but pedestrians received more "
             "reflected heat. Under shade sails the surface was 11 °C cooler and the air 0.4 °C cooler."},
    {"kind": "web", "url": "https://example.com/cooling-centres-survey", "published": "2025-08-05",
     "title": "Who uses cooling centres?", "publisher": "Rivermouth Health Watch",
     "text": "In a survey of 900 residents over 70, 31% knew where their nearest cooling centre was. "
             "Opening after 18:00 was the change they asked for most."},
    {"kind": "document", "name": "rivermouth-heat-plan.pdf", "published": "2025-02-10",
     "url": "https://example.org/docs/rivermouth-heat-plan.pdf",
     "title": "Rivermouth heat plan", "publisher": "City of Rivermouth",
     "text": "Heat-related ambulance calls fell from 412 in summer 2022 to 298 in summer 2024. Phone calls to residents "
             "living alone started in 2023. The plan costs $1.8 million a year, of which $1.1 million is for street trees."},
    {"kind": "document", "name": "eastvale-budget.pdf", "published": "2025-01-15",
     "url": "https://example.org/docs/eastvale-budget.pdf",
     "title": "Eastvale cooling budget", "publisher": "City of Eastvale",
     "text": "Roof painting cost $14 per square metre. A street tree cost $900 to plant and $45 a year to water."},
]
SHOWN = ("title", "publisher", "url", "published", "text")  # what a tool may return

# Words whose searches get no answer. Empty unless a demo or a test simulates an outage.
OUTAGES: set[str] = set()
TOO_COMMON = {"city", "cities", "heat", "summer", "what", "with", "from", "does", "work", "best", "that", "their"}


def words_of(text: str) -> set[str]:
    """First 5 letters of each longer word, so 'roof' and 'roofs', 'cool' and 'cooling' mostly match."""
    return {w[:5].rstrip("s") for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in TOO_COMMON}


def search(query: str) -> list[dict]:
    """A tiny keyword search. An empty list means: the search ran and nothing matched."""
    if any(word in query.lower() for word in OUTAGES):
        raise TimeoutError("no answer after 10 s")
    wanted = words_of(query)
    hits = [(len(wanted & words_of(s["title"] + " " + s["text"])), s) for s in SOURCES if s["kind"] == "web"]
    hits = sorted((h for h in hits if h[0]), key=lambda h: -h[0])[:3]
    return [{k: s[k] for k in SHOWN} for _, s in hits]


def document(name: str) -> dict | None:
    return next(({k: s[k] for k in SHOWN} for s in SOURCES if s.get("name") == name), None)


def document_names() -> list[str]:
    return [s["name"] for s in SOURCES if s["kind"] == "document"]


def source_at(url: str) -> dict | None:
    return next((s for s in SOURCES if s["url"] == url), None)
