import { leavesToday } from "./warehouse";

test("the clock in Berlin counts, in winter and in summer", () => {
  expect(leavesToday(new Date("2026-01-15T12:30:00Z"))).toBe(true); // 1:30 pm in Berlin
  expect(leavesToday(new Date("2026-07-15T12:30:00Z"))).toBe(false); // 2:30 pm in Berlin
});
