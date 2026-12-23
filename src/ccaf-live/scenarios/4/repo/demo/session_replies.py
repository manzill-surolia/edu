"""For agent/legacy_session.py: two sessions with a colleague's edit in between, then two forks."""

from claude_env import reply, text, tool_use

TASK = "Plan tests for this legacy code, most valuable first."
COLLEAGUE_EDIT = {"file_path": "shop/pricing.py",
                  "old_string": "/ 2\n    if weight > 20:\n        fee += 9",
                  "new_string": "/ 2\n    if weight > 20:\n        fee += 4"}
IDEAS = ["first write tests that record what the code does today", "first fix the tax rate, then write tests"]
SCRIPT = [
    reply("tool_use", tool_use("t1", "write_plan", {"steps": [
        "shop/pricing.py: every price starts here", "shop/invoice.py: what customers pay", "shop/labels.py: printed price"]})),
    reply("tool_use", tool_use("t2", "Read", {"file_path": "shop/pricing.py"}),
          tool_use("t3", "Read", {"file_path": "shop/invoice.py"})),
    reply("tool_use", text("Invoices use a module-level tax rate. Does anything change it?"),
          tool_use("t4", "Read", {"file_path": "shop/tax.py"}),
          tool_use("t5", "Grep", {"pattern": r"\bRATE\b", "output_mode": "content"})),
    reply("tool_use", tool_use("t6", "note", {"finding": "shop/nightly.py sets tax.RATE to 0.175 and never resets it, "
                                                         "so invoices made later in the same process are too low"}),
          tool_use("t7", "write_plan", {"steps": [
              "shop/tax.py + shop/nightly.py: prove the rate leaks, before any invoice test",
              "shop/invoice.py: set tax.RATE in each test", "shop/pricing.py: add zones B and C",
              "shop/labels.py: printed price"]})),
    reply("end_turn", text("The nightly job changes the tax rate for whatever runs after it in the same process, "
                           "tests included, so that comes first.")),
    # Session 2
    reply("tool_use", tool_use("t8", "Read", {"file_path": "shop/pricing.py"})),
    reply("end_turn", text("Yes. Only the surcharge on heavy returns changed, so add a test for it to the pricing step; "
                           "the tax rate still comes first.")),
    # The two forks
    reply("end_turn", text("The tests would lock in the leaking tax rate as if it were intended.")),
    reply("end_turn", text("Archive totals could change, with no test yet to show it.")),
]
