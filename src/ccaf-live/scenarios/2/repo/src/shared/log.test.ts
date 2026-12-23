import { expect, test } from "vitest";
import { logLine } from "./log";

test("drops everything that is not part of the log format", () => {
  const line = { level: "info" as const, event: "order.created", parcelId: "PX-1001", phone: "a phone number" };
  expect(JSON.parse(logLine(line))).toEqual({ level: "info", event: "order.created", parcelId: "PX-1001" });
});
