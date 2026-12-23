"""S3.2 · The research brief: the question, the areas an answer has to cover, and what can be compared"""

from __future__ import annotations

QUESTION = "How do cities cut heat in summer, and what works best?"
# This broad question needs all five areas. "What does one street tree cost?" would need one, and one subagent.
AREAS = {
    "greenery": "trees and parks",
    "buildings": "roofs and homes",
    "streets": "pavement and shade",
    "people": "older residents, cooling centres",
    "cost": "what the measures cost",
}

# Code compares two findings only when they have the same measure. "other" is never compared.
MEASURES = ["tree_cooling_air_c", "roof_cooling_indoor_c", "pavement_cooling_c", "ambulance_calls", "other"]
