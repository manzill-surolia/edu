"""
The prompt for vehicle claims: short instructions, four worked examples.

The examples are not labelled claims (claims/).
  - An example that is also a test claim shows Claude the answer,
    and then the new accuracy means nothing.
  - tests/test_extraction.py checks it.
"""

from __future__ import annotations

import json

from extraction.schema import FIELDS

INSTRUCTIONS = """You extract vehicle insurance claims. Record what the claim says, and never fill a gap with a likely value.

Give a confidence from 0 to 1 for each field: how sure you are that the value can be used as it stands. A null has no value \
to use, so its confidence is low."""


def answer(values: tuple, sure: tuple, *flags: str) -> dict:
    names = FIELDS["vehicle"]
    return {**dict(zip(names, values)), "confidence": dict(zip(names, sure)), "flags": list(flags)}


# Step 6: Include 3-4 examples covering the mistakes found: targeted few-shot examples that show the reasoning.
#
#   The measuring showed vehicle claims going wrong in three ways, a range turned into one amount, a report date taken for the day of loss and a model name cut short, so each gets a worked example with its reason, and a plain claim shows a full answer.
#
#   Good practice: add a worked example, with its reasoning, for each kind of mistake you measured, and keep the examples out of the test set, so the score stays honest.
#   Bad practice: using a labelled test item as an example: Claude sees its answer, so the new accuracy looks better and means nothing.
#
#   Each example has the claim, a why and the answer with a confidence per field, and none is a labelled claim, or Claude would see the test's answer: system_prompt(examples) puts EXAMPLES in the prompt.
EXAMPLES = [
    # A claim that gives everything: answer(values, sure, *flags) records four values, each with a high confidence.
    {"shows": "everything is given: four values",
     "claim": "Damaged Vehicle: 2019 Honda Civic\nRepair Estimate: $14,500\nClaimant: John Smith\nDate of Loss: March 15, 2024",
     "why": "One amount, one day of loss, a make and a model.",
     "answer": answer((14500, "2024-03-15", "Honda", "Civic"), (0.98, 0.97, 0.99, 0.98))},
    # A range is not one amount and an unclear day is not a day: both are null, with a low confidence and a flag.
    {"shows": "a range, and an unclear day: two nulls",
     "claim": "Policy: VP-2024-001\nCovered vehicle: 2021 Toyota Camry\nEstimated damage: Between $8k-$12k\nLoss date: unclear from paperwork",
     "why": "A range is not one amount, so claimAmount is null: neither end and not the middle. No day is given either.",
     "answer": answer((None, None, "Toyota", "Camry"), (0.3, 0.1, 0.98, 0.98), "amount_is_range", "date_unclear")},
    # Only the day of the call is printed, so dateOfLoss is null, not April 9.
    {"shows": "only the day of the report: dateOfLoss is null",
     "claim": "Phone note of April 9, 2024. The caller's 2016 Nissan Murano was scratched in a garage. Quote from the shop: $890.",
     "why": "April 9 is the day of the call. The claim doesn't say when the damage happened, so dateOfLoss is null.",
     "answer": answer((890, None, "Nissan", "Murano"), (0.97, 0.1, 0.99, 0.98), "date_missing")},
    # The Range Rover Sport is a model of its own, and the final invoice, not the first quote, is the amount claimed.
    {"shows": "a long model name, and the last of two amounts",
     "claim": "2020 Land Rover Range Rover Sport HSE, hit on 7 April 2024.\nFirst quote $5,200, final invoice $5,650. We claim the invoice.",
     "why": "The Range Rover Sport is another model than the Range Rover. HSE is a trim level. The final invoice is what is claimed.",
     "answer": answer((5650, "2024-04-07", "Land Rover", "Range Rover Sport"), (0.95, 0.97, 0.98, 0.94))},
]


def system_prompt(examples: list[dict]) -> str:
    """The same text for every claim. The examples are in tags, so Claude can't take their numbers for the claim's."""
    shots = "\n".join(f"<example>\n<claim>\n{e['claim']}\n</claim>\n<why>{e['why']}</why>\n<answer>{json.dumps(e['answer'])}</answer>\n</example>"
                      for e in examples)
    return f"{INSTRUCTIONS}\n\n<examples>\n{shots}\n</examples>" if examples else INSTRUCTIONS
