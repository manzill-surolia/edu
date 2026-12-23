"""For agent/fix_bug.py: one bug report. The first Edit is too short on purpose, so you see it refused."""

from claude_env import reply, text, tool_use

TASK = ("Customers sending back a heavy parcel (over 20 kg) pay 9 extra. It should be 4. "
        "The 9 extra for sending a heavy parcel is right.")
SCRIPT = [
    reply("tool_use", text("I'll find where returns are priced."), tool_use("t1", "Grep", {"pattern": "return_fee"})),
    reply("tool_use", tool_use("t2", "Glob", {"pattern": "**/*test*.py"})),
    reply("tool_use", tool_use("t3", "Read", {"file_path": "shop/pricing.py"})),
    reply("tool_use", tool_use("t4", "Edit", {"file_path": "shop/pricing.py",
                                              "old_string": "fee += 9", "new_string": "fee += 4"})),
    reply("tool_use", tool_use("t5", "Edit", {
        "file_path": "shop/pricing.py",
        "old_string": "fee = ZONES[zone] / 2\n    if weight > 20:\n        fee += 9",
        "new_string": "fee = ZONES[zone] / 2\n    if weight > 20:\n        fee += 4"})),
    reply("tool_use", tool_use("t6", "Bash", {"command": "python tests.py"})),
    reply("end_turn", text("Heavy returns now cost 4 extra instead of 9, changed in return_fee in "
                           "shop/pricing.py. Sending a heavy parcel still costs 9 extra, and all four tests pass.")),
]
