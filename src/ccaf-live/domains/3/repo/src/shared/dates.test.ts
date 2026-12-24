import { dayText, daysLater } from "./dates";

test("a day is written with the name of the month", () => {
  expect(dayText(new Date(2026, 2, 9))).toBe("9 March 2026");
});

test("days later can be in the next month", () => {
  expect(daysLater(new Date(2026, 2, 9, 15), 30)).toEqual(new Date(2026, 3, 8, 15));
});
