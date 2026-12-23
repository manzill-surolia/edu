import { monthlyLine } from "./monthly";

const db = (...cents: number[]) => ({ payments: async () => cents.map((amountCents) => ({ amountCents })) });

describe("monthlyLine", () => {
  test("adds up the payments in cents and shows dollars", async () => {
    expect(await monthlyLine(db(100000, 20000, 450), "2026-06")).toBe("2026-06: $1,204.50 in 3 payments");
  });

  test("shows zero for a month without payments", async () => {
    expect(await monthlyLine(db(), "2026-07")).toBe("2026-07: $0.00 in 0 payments");
  });

  test("passes a database error on", async () => {
    const broken = { payments: async () => { throw new Error("no connection"); } };
    await expect(monthlyLine(broken, "2026-06")).rejects.toThrow("no connection");
  });
});
