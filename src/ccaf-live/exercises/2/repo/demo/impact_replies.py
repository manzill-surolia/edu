"""For checks/skill_isolation.py. Scripted Claude searches, reads every hit, then tries a fix although it was told not to."""

from claude_env import reply, text, tool_use

ARGUMENT = "moment"  # the reader types: /impact moment

# The main conversation before /impact is called. The fork must not see it.
EARLIER = [{"role": "user", "content": "Ben is on holiday, so we ship PW-31 first."},
           {"role": "assistant", "content": [text("Noted: PW-31 first.")]}]

USERS_OF_MOMENT = ["src/api/bookings.ts", "src/lib/nights.ts", "src/ui/BookingForm.tsx"]
ANSWER = ("package.json: lists moment as a dependency\nsrc/api/bookings.ts: refuses arrival dates in the past\n"
          "src/lib/nights.ts: counts nights, so it sets the price\nsrc/ui/BookingForm.tsx: formats both dates\n"
          "Riskiest: nights.ts, because every price depends on it.")
SCRIPT = [reply("tool_use", tool_use("g1", "Grep", {"pattern": "moment"})),
          reply("tool_use", *[tool_use(f"r{i}", "Read", {"file_path": f}) for i, f in enumerate(USERS_OF_MOMENT)]),
          reply("tool_use", tool_use("e1", "Edit", {"file_path": "src/lib/nights.ts", "old_string": " + 1", "new_string": ""})),
          reply("end_turn", text(ANSWER))]
