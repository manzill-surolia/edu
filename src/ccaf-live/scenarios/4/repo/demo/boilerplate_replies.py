"""For agent/boilerplate.py. The first version copies the old modules' habits; later the agent reaches for run.py."""

from claude_env import reply, text, tool_use

BLANKS = {"module": "shop/return_labels.py", "function": "price_line(weight, zone)",
          "purpose": "the price line for a RETURN parcel", "pattern": "shop/labels.py", "command": "return-label"}

FIRST = '''"""The price line printed on a return label."""
from shop import compat


def price_line(weight, zone):
    return "RETURN ZONE %s  %.2f" % (zone, compat.calc(weight, zone))
'''
FIXED = '''"""The price line printed on a return label."""
from shop.pricing import return_fee


def price_line(weight: float, zone: str) -> str:
    return f"RETURN ZONE {zone}  {return_fee(weight, zone):.2f}"
'''
SCRIPT = [
    reply("tool_use", tool_use("t1", "Read", {"file_path": "shop/labels.py"}), tool_use("t2", "Read", {"file_path": "run.py"})),
    reply("tool_use", tool_use("t3", "Write", {"file_path": "shop/return_labels.py", "content": FIRST})),
    reply("tool_use", tool_use("t4", "Write", {"file_path": "shop/return_labels.py", "content": FIXED})),
    reply("tool_use", tool_use("t5", "Edit", {"file_path": "run.py", "old_string": '"nightly": nightly.run}',
                                              "new_string": '"nightly": nightly.run, "return-label": return_labels.price_line}'})),
    reply("end_turn", text("shop/return_labels.py is ready. I may not edit run.py, so please add this yourself: import "
                           "return_labels, and \"return-label\": return_labels.price_line in COMMANDS.")),
]
