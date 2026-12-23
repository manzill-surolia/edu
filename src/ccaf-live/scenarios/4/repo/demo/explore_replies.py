"""For agent/explore.py: who calls shipping_fee? One call per round, in the order of the page's flow."""

from claude_env import reply, text, tool_use

FUNCTION = "shipping_fee"
TASK = "We want to change shipping_fee in shop/pricing.py. Which files call it, directly or under another name?"
SCRIPT = [
    reply("tool_use", text("I'll start at the entry point."), tool_use("t1", "Grep", {"pattern": "__main__"})),
    reply("tool_use", tool_use("t2", "Read", {"file_path": "run.py"})),
    reply("tool_use", tool_use("t3", "Grep", {"pattern": "shipping_fee", "output_mode": "content"})),
    reply("tool_use", text("compat.py passes it on. Which names does it export?"),
          tool_use("t4", "Read", {"file_path": "shop/compat.py"})),
    reply("tool_use", tool_use("t5", "Grep", {"pattern": r"\b(get_rate|calc)\b", "output_mode": "content"})),
    reply("end_turn", text("shop/compat.py: calls it, and re-exports it as calc and get_rate\n"
                           "shop/invoice.py: as get_rate\n"
                           "shop/labels.py: as compat.calc\n"
                           "shop/nightly.py: as calc, renamed to price_it\n"
                           "tests.py: directly")),
]
