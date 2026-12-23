import { describe, expect, test } from "vitest";
import { dueDate } from "./due-date";

describe("dueDate", () => {
  test("gives a book 28 days", () => {
    expect(dueDate(new Date("2026-03-02"), "book")).toEqual(new Date("2026-03-30"));
  });
});
